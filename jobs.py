import json
import math
import re
import sqlite3
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from urllib.parse import urljoin, urlparse

import certifi
import feedparser
import requests
from bs4 import BeautifulSoup

from career_engine import (
    CAREER_TRACKS,
    DB_PATH,
    ELIGIBLE_INDIA,
    INELIGIBLE_INDIA,
    analyze_experience,
    classify_career_track,
    has_job_alerted,
    initialize_database,
    is_fresher_experience,
    is_fully_remote,
    india_eligibility_status,
    mark_job_alerted,
    mentions_india,
    normalize_text,
    normalize_url,
    record_collection_run,
    save_job,
    score_job,
)
from telegram_utils import send_telegram_message
from telegram_bot import enqueue_job_alerts


BASE_DIR = Path(__file__).resolve().parent

SENT_JOBS_PATH = BASE_DIR / "sent_jobs.json"
USER_AGENT = "VishesCareerBot/1.0"
SOURCE_SPECS = (
    ("We Work Remotely", "rss", "https://weworkremotely.com/categories/remote-programming-jobs.rss"),
    ("Remote OK", "remoteok", "https://remoteok.com/api"),
    ("Himalayas", "himalayas", "https://himalayas.app/jobs/api?limit=100"),
    ("Remotive", "remotive", "https://remotive.com/api/remote-jobs?limit=100"),
    ("Jobicy", "jobicy", "https://jobicy.com/api/v2/remote-jobs?count=100"),
    ("Arbeitnow", "arbeitnow", "https://www.arbeitnow.com/api/job-board-api"),
    ("OpenAI", "ashby", "https://api.ashbyhq.com/posting-api/job-board/openai?includeCompensation=true"),
    (
        "Anthropic",
        "greenhouse",
        "https://boards-api.greenhouse.io/v1/boards/anthropic/jobs?content=true&pay_transparency=true",
    ),
    (
        "Databricks",
        "greenhouse",
        "https://boards-api.greenhouse.io/v1/boards/databricks/jobs?content=true&pay_transparency=true",
    ),
    (
        "Scale AI",
        "greenhouse",
        "https://boards-api.greenhouse.io/v1/boards/scaleai/jobs?content=true&pay_transparency=true",
    ),
    (
        "GitLab",
        "greenhouse",
        "https://boards-api.greenhouse.io/v1/boards/gitlab/jobs?content=true&pay_transparency=true",
    ),
    (
        "Dropbox",
        "greenhouse",
        "https://boards-api.greenhouse.io/v1/boards/dropbox/jobs?content=true&pay_transparency=true",
    ),
    ("Spotify", "lever", "https://api.lever.co/v0/postings/spotify?mode=json"),
)
SOURCE_LIMITATIONS = {
    "Working Nomads": "Not integrated: the probed public RSS URL returned HTTP 404; no replacement feed/API was verified.",
    "Remote.co": "Not integrated: the public feed probe timed out; no stable public API/feed was verified.",
    "Jobspresso": "Not integrated: the public RSS feed returned no entries during the latest check.",
}

FRESHER_ROLE_PATTERN = re.compile(
    r"\b(?:fresher|graduate|new grad|entry[- ]level|intern)\b",
    re.IGNORECASE,
)
SENIOR_ROLE_PATTERN = re.compile(
    r"\b(?:senior|sr\.?|lead|principal|staff|director|head of|manager)\b",
    re.IGNORECASE,
)
SENIOR_REQUIREMENT_PATTERN = re.compile(
    r"\b(?:senior[- ]level|principal[- ]level|staff[- ]level)\s+"
    r"(?:role|position|candidate|experience)\b|"
    r"\b(?:seeking|looking for|requires?)\s+(?:a\s+)?"
    r"(?:senior|lead|principal|staff)\s+(?:engineer|scientist|developer|candidate)\b",
    re.IGNORECASE,
)


def request_source(url, attempts=3):
    last_error = None
    attempts = max(1, attempts)
    for attempt in range(attempts):
        try:
            response = requests.get(
                url,
                timeout=20,
                headers={
                    "Accept": "application/json, application/rss+xml, application/xml, text/xml",
                    "User-Agent": USER_AGENT,
                },
                verify=certifi.where(),
            )
            response.raise_for_status()
            return response
        except requests.RequestException as error:
            last_error = error
            if attempt < attempts - 1:
                time.sleep(2**attempt)
    raise RuntimeError(f"Unable to fetch source after {attempts} attempts: {last_error}")


def html_text(value):
    return normalize_text(BeautifulSoup(value or "", "html.parser").get_text(" ", strip=True))


def source_job(
    title,
    description,
    link,
    source,
    company="",
    location="",
    location_restrictions="",
    remote=None,
    workplace_type="",
    employment_type="",
    salary="",
    published="",
    closing="",
    seniority="",
):
    if not title or not link:
        return None
    return {
        "title": normalize_text(title),
        "summary": html_text(description),
        "link": link,
        "source": source,
        "company": normalize_text(company),
        "location": location,
        "location_restrictions": location_restrictions,
        "remote": remote,
        "workplace_type": normalize_text(workplace_type),
        "employment_type": normalize_text(employment_type),
        "salary": normalize_text(salary),
        "published": published,
        "closing": closing,
        "seniority": normalize_text(seniority),
    }


def parse_we_work_remotely(response, source):
    feed = feedparser.parse(response.content)
    if feed.bozo and not feed.entries:
        raise ValueError(f"{source} returned an invalid RSS feed")
    jobs = []
    for entry in feed.entries:
        content = " ".join(
            [entry.get("summary", "")]
            + [item.get("value", "") for item in entry.get("content", [])]
        )
        item = source_job(
            entry.get("title", ""),
            content,
            entry.get("link", ""),
            source,
            published=entry.get("published", ""),
            closing=entry.get("expirationDate") or entry.get("deadline") or "",
            remote=True,
        )
        if item:
            jobs.append(item)
    return jobs


def parse_remote_ok(response, source):
    data = response.json()
    if not isinstance(data, list):
        raise ValueError("Remote OK returned an unexpected response")
    jobs = []
    for item in data:
        if not isinstance(item, dict) or not item.get("position"):
            continue
        summary = " ".join(
            [item.get("description", "")]
            + [str(tag) for tag in item.get("tags", [])]
        )
        job = source_job(
            item.get("position"),
            summary,
            item.get("url", ""),
            source,
            company=item.get("company", ""),
            location=item.get("location", ""),
            remote=True,
            salary=item.get("salary", ""),
            published=item.get("date") or item.get("epoch") or "",
            closing=item.get("expiration_date") or item.get("deadline") or "",
        )
        if job:
            jobs.append(job)
    return jobs


def parse_himalayas(response, source):
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ValueError("Himalayas returned an unexpected response")
    jobs = []
    for item in data["jobs"]:
        job = source_job(
            item.get("title", ""),
            item.get("description", ""),
            item.get("applicationLink", ""),
            source,
            company=item.get("companyName", ""),
            location_restrictions=item.get("locationRestrictions", []),
            remote=True,
            salary=" ".join(
                str(value)
                for value in (item.get("minSalary"), item.get("maxSalary"), item.get("currency"))
                if value
            ),
            seniority=item.get("seniority", ""),
            published=(
                item.get("pubDate")
                or item.get("publishedAt")
                or item.get("createdAt")
                or item.get("datePosted")
                or ""
            ),
            closing=(
                item.get("expirationDate")
                or item.get("expiresAt")
                or item.get("validThrough")
                or item.get("applicationDeadline")
                or item.get("deadline")
                or ""
            ),
        )
        if job:
            jobs.append(job)
    return jobs


def parse_remotive(response, source):
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ValueError("Remotive returned an unexpected response")
    jobs = []
    for item in data["jobs"]:
        job = source_job(
            item.get("title", ""),
            item.get("description", ""),
            item.get("url", ""),
            source,
            company=item.get("company_name", ""),
            location=item.get("candidate_required_location", ""),
            remote=True,
            salary=item.get("salary", ""),
            published=item.get("publication_date", ""),
            closing=item.get("expiration_date") or item.get("deadline") or "",
        )
        if job:
            jobs.append(job)
    return jobs


def parse_jobicy(response, source):
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ValueError("Jobicy returned an unexpected response")
    jobs = []
    for item in data["jobs"]:
        job = source_job(
            item.get("jobTitle") or item.get("title", ""),
            item.get("jobDescription") or item.get("jobExcerpt") or item.get("description", ""),
            item.get("url") or item.get("jobUrl") or item.get("applicationLink", ""),
            source,
            company=item.get("companyName") or item.get("company", ""),
            location=item.get("jobGeo") or item.get("location") or item.get("geo", ""),
            remote=True,
            salary=item.get("annualSalary") or item.get("salary", ""),
            published=(
                item.get("pubDate")
                or item.get("publishedAt")
                or item.get("datePosted")
                or item.get("createdAt")
                or ""
            ),
            closing=(
                item.get("expirationDate")
                or item.get("expiresAt")
                or item.get("validThrough")
                or item.get("applicationDeadline")
                or item.get("deadline")
                or ""
            ),
        )
        if job:
            jobs.append(job)
    return jobs


def parse_arbeitnow(response, source):
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise ValueError("Arbeitnow returned an unexpected response")
    jobs = []
    for item in data["data"]:
        description = " ".join(
            [item.get("description", "")]
            + [str(tag) for tag in item.get("tags", [])]
        )
        job = source_job(
            item.get("title", ""),
            description,
            item.get("url", ""),
            source,
            company=item.get("company_name", ""),
            location=item.get("location", ""),
            remote=item.get("remote"),
            salary=item.get("salary", ""),
            published=item.get("created_at", ""),
            closing=(
                item.get("expiration_date")
                or item.get("expires_at")
                or item.get("valid_through")
                or item.get("deadline")
                or ""
            ),
        )
        if job:
            jobs.append(job)
    return jobs


def parse_greenhouse(response, source):
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ValueError(f"{source} returned an unexpected Greenhouse response")
    jobs = []
    for item in data["jobs"]:
        if not isinstance(item, dict):
            continue
        location = item.get("location") or ""
        if isinstance(location, dict):
            location = location.get("name", "")
        salary = greenhouse_salary(item.get("pay_input_ranges"))
        job = source_job(
            item.get("title", ""),
            unescape(item.get("content", "")),
            item.get("absolute_url", ""),
            source,
            company=item.get("company_name") or source,
            location=location,
            published=item.get("first_published") or item.get("updated_at", ""),
            closing=item.get("application_deadline", ""),
            salary=salary,
            employment_type=greenhouse_employment_type(item.get("metadata")),
        )
        if job:
            jobs.append(job)
    return jobs


def greenhouse_salary(ranges):
    if not isinstance(ranges, list):
        return ""
    for item in ranges:
        if not isinstance(item, dict):
            continue
        title = html_text(item.get("title", "")).lower()
        if re.search(r"\b(?:bonus|commission|equity|stock|incentive)\b", title):
            continue
        period_text = f'{title} {html_text(item.get("blurb", "")).lower()}'
        if re.search(r"\b(?:hourly|per hour|an hour|/ ?hr)\b", period_text):
            period = "hour"
        elif re.search(r"\b(?:annual(?:ly)?|yearly|per year|a year|/ ?yr)\b", period_text):
            period = "year"
        elif re.search(r"\b(?:monthly|per month|a month)\b", period_text):
            period = "month"
        else:
            continue
        currency = normalize_text(item.get("currency_type", "")).upper()
        if not currency:
            continue
        divisor = 1 if currency in {
            "BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW",
            "PYG", "RWF", "UGX", "UYI", "VND", "VUV", "XAF", "XOF", "XPF",
        } else 1000 if currency in {"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"} else 100
        minimum = item.get("min_cents")
        maximum = item.get("max_cents")
        try:
            minimum = float(minimum) / divisor if minimum is not None else None
            maximum = float(maximum) / divisor if maximum is not None else None
        except (TypeError, ValueError):
            continue
        salary = format_salary_range(minimum, maximum, currency, period)
        if salary:
            return salary
    return ""


def greenhouse_employment_type(metadata):
    if not isinstance(metadata, list):
        return ""
    for item in metadata:
        if not isinstance(item, dict) or normalize_text(item.get("name", "")).lower() != "employment type":
            continue
        value = item.get("value")
        return value if isinstance(value, str) else ""
    return ""


def format_salary_range(minimum, maximum, currency, period):
    def format_part(value):
        if value is None:
            return ""
        try:
            number = float(value)
        except (TypeError, ValueError):
            return ""
        if not math.isfinite(number):
            return ""
        return f"{number:,.0f}" if number.is_integer() else f"{number:,.2f}".rstrip("0").rstrip(".")

    low, high = format_part(minimum), format_part(maximum)
    if not low and not high:
        return ""
    amount = f"{low}-{high}" if low and high else low or high
    return f"{currency} {amount} per {period}"


def parse_ashby(response, source):
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ValueError("Ashby returned an unexpected response")
    jobs = []
    for item in data["jobs"]:
        if not isinstance(item, dict):
            continue
        workplace_type = item.get("workplaceType", "")
        remote = None
        if normalize_text(workplace_type):
            remote = normalize_text(workplace_type).lower() in {"remote", "fully remote"}
        elif isinstance(item.get("isRemote"), bool):
            remote = item["isRemote"]
        restrictions = item.get("locationRestrictions") or ""
        if isinstance(restrictions, list):
            restrictions = ", ".join(normalize_text(value) for value in restrictions)
        job = source_job(
            item.get("title", ""),
            item.get("descriptionHtml") or item.get("descriptionPlain", ""),
            item.get("jobUrl") or item.get("applyUrl", ""),
            source,
            company=item.get("companyName") or source,
            location=item.get("location", ""),
            location_restrictions=restrictions,
            remote=remote,
            workplace_type=workplace_type,
            employment_type=item.get("employmentType", ""),
            salary=ashby_salary(item.get("compensation")),
            published=item.get("publishedAt", ""),
            seniority=item.get("seniority", ""),
        )
        if job:
            jobs.append(job)
    return jobs


def ashby_salary(compensation):
    if not isinstance(compensation, dict):
        return ""
    tiers = compensation.get("compensationTiers", [])
    if not isinstance(tiers, list):
        return ""
    periods = {
        "1 YEAR": "year",
        "1 MONTH": "month",
        "1 HOUR": "hour",
        "1 DAY": "day",
    }
    for tier in tiers:
        components = tier.get("components", []) if isinstance(tier, dict) else []
        if not isinstance(components, list):
            continue
        for component in components:
            if not isinstance(component, dict) or component.get("compensationType") != "Salary":
                continue
            period = periods.get(normalize_text(component.get("interval", "")).upper())
            currency = normalize_text(component.get("currencyCode", "")).upper()
            if not period or not currency:
                continue
            salary = format_salary_range(
                component.get("minValue"),
                component.get("maxValue"),
                currency,
                period,
            )
            if salary:
                return salary
    return ""


def parse_lever(response, source):
    data = response.json()
    if not isinstance(data, list):
        raise ValueError("Lever returned an unexpected response")
    jobs = []
    for item in data:
        if not isinstance(item, dict):
            continue
        categories = item.get("categories")
        categories = categories if isinstance(categories, dict) else {}
        description = item.get("description") or ""
        for section in item.get("lists", []) if isinstance(item.get("lists"), list) else []:
            if not isinstance(section, dict):
                continue
            heading = section.get("text", "")
            body = section.get("content", "")
            description += f" <h3>{heading}</h3> {body}" if heading else f" {body}"
        description += f' {item.get("additional") or ""}'
        workplace_type = item.get("workplaceType", "")
        remote = None
        if normalize_text(workplace_type):
            remote = normalize_text(workplace_type).lower() in {"remote", "fully remote"}
        elif isinstance(item.get("remote"), bool):
            remote = item["remote"]
        salary_data = item.get("salaryRange")
        salary = ""
        if isinstance(salary_data, dict):
            periods = {
                "per-year-salary": "year",
                "per-month-salary": "month",
                "per-hour-wage": "hour",
            }
            period = periods.get(normalize_text(salary_data.get("interval", "")).lower())
            currency = normalize_text(salary_data.get("currency", "")).upper()
            if period and currency:
                salary = format_salary_range(
                    salary_data.get("min"),
                    salary_data.get("max"),
                    currency,
                    period,
                )
        created_at = item.get("createdAt", "")
        if isinstance(created_at, (int, float)):
            try:
                created_at = datetime.fromtimestamp(
                    created_at / 1000, tz=timezone.utc
                ).isoformat()
            except (OverflowError, OSError, ValueError):
                created_at = ""
        job = source_job(
            item.get("text", ""),
            description,
            item.get("hostedUrl", ""),
            source,
            company=item.get("company", "") or source,
            location=categories.get("location", ""),
            location_restrictions=item.get("country", ""),
            remote=remote,
            workplace_type=workplace_type,
            employment_type=categories.get("commitment", ""),
            salary=salary,
            published=created_at,
            seniority=item.get("seniority", ""),
        )
        if job:
            jobs.append(job)
    return jobs


SOURCE_PARSERS = {
    "rss": parse_we_work_remotely,
    "remoteok": parse_remote_ok,
    "himalayas": parse_himalayas,
    "remotive": parse_remotive,
    "jobicy": parse_jobicy,
    "arbeitnow": parse_arbeitnow,
    "greenhouse": parse_greenhouse,
    "ashby": parse_ashby,
    "lever": parse_lever,
}


def fetch_source_jobs(source, source_type, url):
    response = request_source(url)
    return SOURCE_PARSERS[source_type](response, source)


def get_application_link(job_url):
    blocked_domains = (
        "weworkremotely.com",
        "remoteok.com",
        "remotive.com",
        "jobicy.com",
        "arbeitnow.com",
        "himalayas.app",
        "linkedin.com",
        "facebook.com",
        "twitter.com",
        "x.com",
        "instagram.com",
        "youtube.com",
    )
    application_domains = (
        "greenhouse.io",
        "lever.co",
        "ashbyhq.com",
        "workable.com",
        "smartrecruiters.com",
        "myworkdayjobs.com",
        "jobvite.com",
        "icims.com",
    )
    application_words = (
        "apply",
        "application",
        "apply now",
        "apply for this job",
        "start application",
        "submit application",
    )
    if any(
        hostname == domain or hostname.endswith(f".{domain}")
        for hostname in [(urlparse(job_url).hostname or "").lower().removeprefix("www.")]
        for domain in application_domains
    ):
        return job_url
    try:
        response = request_source(job_url, attempts=1)
    except (requests.RequestException, RuntimeError) as error:
        print(f"Application link lookup failed: {error}")
        return job_url

    soup = BeautifulSoup(response.text, "html.parser")
    candidates = []
    for link in soup.find_all("a", href=True):
        full_url = urljoin(job_url, link["href"])
        hostname = (urlparse(full_url).hostname or "").lower().removeprefix("www.")
        if not full_url.startswith(("http://", "https://")):
            continue
        if any(hostname == domain or hostname.endswith(f".{domain}") for domain in blocked_domains):
            continue
        label = " ".join(
            value
            for value in (
                link.get_text(" ", strip=True),
                link.get("aria-label", ""),
                link.get("title", ""),
            )
            if value
        ).lower()
        score = 0
        if any(
            hostname == domain or hostname.endswith(f".{domain}")
            for domain in application_domains
        ):
            score += 100
        if any(word in label for word in application_words):
            score += 80
        if any(word in full_url.lower() for word in ("apply", "application", "careers", "jobs")):
            score += 20
        if score >= 80:
            candidates.append((score, full_url))
    candidates.sort(key=lambda candidate: candidate[0], reverse=True)
    return candidates[0][1] if candidates else job_url


def is_ai_role(title):
    return bool(classify_career_track(title))


def job_experience_group(title, description, seniority):
    text = " ".join((title, description, seniority))
    if not is_fresher_experience(title, description, seniority):
        exceeds_two_years = re.search(
            r"\b(?:[3-9]|[1-9]\d*)\+?\s*(?:years?|yrs?)\b|"
            r"\b(?:three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*"
            r"(?:years?|yrs?)\b|\b(?:more than|over|in excess of|greater than)\s+"
            r"(?:2|two)\s*(?:years?|yrs?)\b",
            text,
            re.IGNORECASE,
        )
        return "experienced" if exceeds_two_years else "unknown"
    if FRESHER_ROLE_PATTERN.search(text):
        return "fresher"
    return "junior"


def remote_status_for(job):
    description = job["summary"]
    location = job.get("location", "")
    text = f"{description} {location}"
    workplace_type = normalize_text(job.get("workplace_type", "")).lower()
    if workplace_type == "hybrid":
        return "hybrid"
    if workplace_type in {"on-site", "onsite", "office"}:
        return "onsite"
    if re.search(
        r"\b(?:hybrid|part(?:ly|ially) remote|remote (?:is )?(?:optional|an option)|"
        r"days in (?:the )?office|"
        r"(?:mandatory|required|must)\s+(?:office|in[- ]person|on[- ]site)|"
        r"(?:office|in[- ]person|on[- ]site)\s+(?:attendance|visits?)\s+"
        r"(?:is\s+)?(?:mandatory|required)|"
        r"required\s+(?:to\s+)?(?:travel|visit)\s+to\s+(?:the\s+)?office)\b",
        text,
        re.IGNORECASE,
    ):
        return "hybrid"
    if re.search(r"\b(?:on[- ]?site|office[- ]based|in[- ]office)\b", text, re.IGNORECASE):
        return "onsite"
    if workplace_type in {"remote", "fully remote"}:
        return "fully_remote"
    remote = is_fully_remote(
        job["title"],
        description,
        location,
        remote=job.get("remote"),
    )
    if remote:
        return "fully_remote"
    return "unknown"


def india_category(job, remote_status, india_eligible):
    location_text = normalize_text(
        " ".join(
            [
                str(job.get("location", "") or ""),
                str(job.get("location_restrictions", "") or ""),
            ]
        )
    ).lower()
    if not mentions_india(location_text) and not india_eligible:
        return "unknown"
    if remote_status == "fully_remote":
        return "India Remote"
    if re.search(r"\bhybrid\b", job["summary"] + " " + location_text, re.IGNORECASE):
        return "India Hybrid"
    if re.search(r"\bon[- ]?site|in[- ]office|office[- ]based\b", job["summary"] + " " + location_text, re.IGNORECASE):
        return "India Onsite"
    return "unknown"


def format_job_date(value):
    if not value:
        return "Not provided"
    try:
        if isinstance(value, (int, float)) or str(value).isdigit():
            return datetime.fromtimestamp(float(value), tz=timezone.utc).strftime("%Y-%m-%d")
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            parsed = parsedate_to_datetime(str(value))
        return parsed.strftime("%Y-%m-%d")
    except (OverflowError, OSError, TypeError, ValueError):
        return str(value)


def format_salary(job, analysis):
    if job.get("salary"):
        return normalize_text(job["salary"])
    salary = analysis["salary"]
    if salary["min"] is None:
        return "Not specified"
    return (
        f'{salary["currency"]} {salary["min"]:,.0f}-{salary["max"]:,.0f} '
        f'{salary["period"]}'.strip()
    )


def work_classification(job, remote_status, india_status):
    if remote_status == "hybrid":
        return "India Hybrid" if india_status == ELIGIBLE_INDIA else "Hybrid"
    if remote_status == "onsite":
        return "India Onsite" if india_status == ELIGIBLE_INDIA else "Onsite"
    if remote_status != "fully_remote":
        return "Work mode unknown"
    if india_status == ELIGIBLE_INDIA:
        return "Fully Remote — India Eligible"
    if india_status == INELIGIBLE_INDIA:
        return "Fully Remote — Restricted Countries"

    location_text = normalize_text(
        " ".join(
            str(job.get(key, "") or "")
            for key in ("location", "location_restrictions")
        )
    )
    if re.search(r"\b(?:worldwide|anywhere|global(?:ly)?)\b", location_text, re.IGNORECASE):
        return "Fully Remote — Worldwide (India eligibility unknown)"
    return "Fully Remote — India eligibility unknown"


def load_sent_jobs():
    if not SENT_JOBS_PATH.exists():
        return set()
    try:
        with SENT_JOBS_PATH.open(encoding="utf-8") as file:
            values = json.load(file)
    except (OSError, json.JSONDecodeError) as error:
        print(
            "Ignoring unreadable sent_jobs.json "
            f"({error}); jobs already marked notified will not be sent again."
        )
        return set()
    if not isinstance(values, list):
        print("Ignoring sent_jobs.json because it is not a JSON array of URLs.")
        return set()
    urls = set()
    for value in values:
        if isinstance(value, str):
            normalized = normalize_url(value)
            if normalized:
                urls.add(normalized)
    return urls


def append_sent_job(job_url):
    urls = load_sent_jobs()
    normalized_url = normalize_url(job_url)
    if normalized_url and normalized_url not in urls:
        urls.add(normalized_url)
        with SENT_JOBS_PATH.open("w", encoding="utf-8") as file:
            json.dump(sorted(urls), file, indent=4)


def experience_label(job, analysis):
    level = job.get("experience_level") or analysis["experience"]
    requirement = job.get("experience_requirement") or ""
    if requirement == "preferred":
        level = f"{level} (preferred)"
    elif requirement == "required" and level == "Experience not specified":
        level = analysis["experience"]
    if job.get("experience_conflict"):
        level = f"{level} (conflicting requirements)"
    return level


def build_alert(job, analysis, application_url):
    location = (
        job.get("location")
        or job.get("location_restrictions")
        or "Not specified"
    )
    return f"""New AI/ML Opportunity

India eligible

{job["title"]}

{job.get("company") or "Company not specified"} · {location}

- Career track: {job.get("career_track") or "Not classified"}
- Experience: {experience_label(job, analysis)}
- Work mode: Fully Remote
- Location eligibility: India accepted
- Skills: {", ".join(analysis["skills"]) or "Not specified"}
- Salary: {format_salary(job, analysis)}
- Relevance score: {analysis["score"]}/100
- Posted: {format_job_date(job.get("published"))}

India eligibility evidence: India accepted
Application URL (not independently verified): {application_url}
"""


def process_job(job, source, sent_urls, path=DB_PATH):
    title = job["title"]
    career_track = classify_career_track(title, job.get("summary", ""))
    if not career_track:
        return False, False

    link = normalize_url(job.get("link", ""))
    if not link or not urlparse(link).netloc:
        return False, False

    remote_status = remote_status_for(job)
    india_status = india_eligibility_status(
        job["summary"],
        job.get("location", ""),
        job.get("location_restrictions", ""),
    )
    india_eligible = india_status == ELIGIBLE_INDIA
    experience_group = job_experience_group(
        title, job["summary"], job.get("seniority", "")
    )
    experience_analysis = analyze_experience(
        title, job["summary"], job.get("seniority", "")
    )
    title_seniority = " ".join((title, job.get("seniority", "")))
    analysis = score_job(
        title,
        f'{job["summary"]} {job.get("seniority", "")}',
        job.get("company", ""),
        job.get("location") or job.get("location_restrictions", ""),
        job.get("salary", ""),
        india_eligible=india_eligible,
        career_track=career_track,
        experience_level=experience_analysis["level"],
        published=job.get("published", ""),
    )
    if not job.get("company"):
        analysis["dedupe_key"] = "url:" + link

    job_record = {
        **job,
        "source": source,
        "link": link,
        "application_link": job.get("application_link", ""),
        "remote_status": remote_status,
        "india_eligibility": india_status,
        "employment_category": india_category(job, remote_status, india_eligible),
        "career_track": career_track,
        "experience_group": experience_group,
        "experience_level": experience_analysis["level"],
        "experience_requirement": experience_analysis["requirement"],
        "experience_evidence": experience_analysis["evidence"],
        "experience_conflict": experience_analysis["conflict"],
        "company_verification": "Unverified",
        "application_verified": False,
        "analysis": analysis,
    }
    is_new = save_job(job_record, path)
    senior_role = (
        experience_analysis["level"] == "Senior"
        or bool(SENIOR_ROLE_PATTERN.search(title_seniority))
        or bool(SENIOR_REQUIREMENT_PATTERN.search(job["summary"]))
        or experience_group == "experienced"
    )
    if (
        remote_status != "fully_remote"
        or india_status != ELIGIBLE_INDIA
        or senior_role
        or career_track not in CAREER_TRACKS
        or analysis["score"] < 70
        or has_job_alerted(analysis["dedupe_key"], path)
    ):
        return is_new, False
    if link in sent_urls:
        mark_job_alerted(analysis["dedupe_key"], path)
        return is_new, False

    application_url = get_application_link(link)
    application_url = normalize_url(application_url)
    if not application_url or not urlparse(application_url).netloc:
        return is_new, False
    job_record["application_link"] = application_url
    save_job(job_record, path)
    enqueue_job_alerts(job_record, path)
    send_telegram_message(build_alert(job_record, analysis, application_url))

    mark_job_alerted(analysis["dedupe_key"], path)
    append_sent_job(link)
    sent_urls.add(link)
    return is_new, True


def run_global_job_engine(path=DB_PATH):
    initialize_database(path)
    sent_urls = load_sent_jobs()
    totals = {"new_eligible": 0, "unique_jobs": 0, "sources_checked": 0, "issues": []}
    for source, source_type, url in SOURCE_SPECS:
        print(f"Checking {source}")
        try:
            jobs = fetch_source_jobs(source, source_type, url)
        except (
            requests.RequestException,
            RuntimeError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            IndexError,
        ) as error:
            message = f"{source}: {error}"
            print(f"Collection failed: {message}")
            totals["issues"].append(message)
            record_collection_run("jobs", source, False, error=message, path=path)
            continue

        totals["sources_checked"] += 1
        new_count = 0
        alert_count = 0
        processing_issues = []
        for job in jobs:
            try:
                is_new, alerted = process_job(job, source, sent_urls, path)
            except (
                requests.RequestException,
                RuntimeError,
                ValueError,
                sqlite3.Error,
                KeyError,
                TypeError,
                AttributeError,
                OSError,
            ) as error:
                message = f"{source} job processing failed: {error}"
                totals["issues"].append(message)
                processing_issues.append(message)
                print(message)
                continue
            new_count += int(is_new)
            alert_count += int(alerted)
        totals["new_eligible"] += alert_count
        totals["unique_jobs"] += new_count
        record_collection_run(
            "jobs",
            source,
            not processing_issues,
            items=len(jobs),
            error="; ".join(processing_issues),
            path=path,
        )
        print(f"{source}: fetched {len(jobs)}, new AI/ML listings {new_count}, alerts {alert_count}")
    return totals


if __name__ == "__main__":
    result = run_global_job_engine()
    print(
        "Global job collection complete: "
        f'{result["new_eligible"]} new alerts; '
        f'{result["sources_checked"]} sources checked; '
        f'{len(result["issues"])} collection/processing issues'
    )
    if result["issues"]:
        raise SystemExit(1)
