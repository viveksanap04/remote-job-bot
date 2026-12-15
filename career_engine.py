import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from dotenv import load_dotenv


load_dotenv(Path(__file__).resolve().with_name(".env"))

INDIA_TIMEZONE = timezone(timedelta(hours=5, minutes=30))

ELIGIBLE_INDIA = "ELIGIBLE_INDIA"
INELIGIBLE_INDIA = "INELIGIBLE_INDIA"
UNKNOWN_ELIGIBILITY = "UNKNOWN_ELIGIBILITY"


DB_PATH = os.getenv("DATABASE_PATH", "career_intelligence.db")

TRACKING_PARAMETERS = {
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "ref",
    "referrer",
    "source",
    "utm_campaign",
    "utm_medium",
    "utm_source",
    "utm_term",
}

SKILLS = (
    "Python",
    "SQL",
    "Git",
    "Linux",
    "NumPy",
    "Pandas",
    "scikit-learn",
    "Statistics",
    "Mathematics",
    "Machine Learning",
    "Deep Learning",
    "PyTorch",
    "TensorFlow",
    "NLP",
    "Computer Vision",
    "LLMs",
    "RAG",
    "AI Agents",
    "LangChain",
    "Hugging Face",
    "FastAPI",
    "REST APIs",
    "Docker",
    "Kubernetes",
    "MLflow",
    "MLOps",
    "AWS",
    "Azure",
    "GCP",
    "Spark",
    "Kafka",
    "Airflow",
    "Java",
    "C++",
    "JavaScript",
    "TypeScript",
    "React",
    "PostgreSQL",
    "MongoDB",
    "Redis",
    "Data Engineering",
    "Data Analysis",
    "Generative AI",
    "Prompt Engineering",
)

SKILL_ALIASES = {
    "Python": (r"\bpython\b",),
    "SQL": (r"\bsql\b",),
    "Git": (r"\bgit(?:hub|lab)?\b",),
    "Linux": (r"\blinux\b",),
    "NumPy": (r"\bnumpy\b",),
    "Pandas": (r"\bpandas\b",),
    "scikit-learn": (r"\bscikit[- ]learn\b", r"\bsklearn\b"),
    "Statistics": (r"\bstatistics?\b", r"\bstatistical analysis\b"),
    "Mathematics": (r"\bmathematics?\b", r"\blinear algebra\b", r"\bcalculus\b"),
    "Machine Learning": (r"\bmachine learning\b", r"\bml\b"),
    "Deep Learning": (r"\bdeep learning\b",),
    "PyTorch": (r"\bpytorch\b",),
    "TensorFlow": (r"\btensorflow\b",),
    "NLP": (r"\bnlp\b", r"\bnatural language processing\b"),
    "Computer Vision": (r"\bcomputer vision\b",),
    "LLMs": (r"\bllms?\b", r"\blarge language models?\b"),
    "RAG": (r"\brag\b", r"\bretrieval[- ]augmented generation\b"),
    "AI Agents": (r"\bai agents?\b", r"\bagentic ai\b", r"\bagentic workflows?\b"),
    "LangChain": (r"\blangchain\b",),
    "Hugging Face": (r"\bhugging ?face\b",),
    "FastAPI": (r"\bfastapi\b",),
    "REST APIs": (r"\brest(?:ful)? apis?\b", r"\bapi development\b"),
    "Docker": (r"\bdocker\b",),
    "Kubernetes": (r"\bkubernetes\b", r"\bk8s\b"),
    "MLflow": (r"\bmlflow\b",),
    "MLOps": (r"\bmlops\b",),
    "AWS": (r"\baws\b", r"\bamazon web services\b"),
    "Azure": (r"\bazure\b", r"\bmicrosoft azure\b"),
    "GCP": (r"\bgcp\b", r"\bgoogle cloud(?: platform)?\b"),
    "Spark": (r"\bapache spark\b", r"\bpyspark\b", r"\bspark\b"),
    "Kafka": (r"\bapache kafka\b", r"\bkafka\b"),
    "Airflow": (r"\bapache airflow\b", r"\bairflow\b"),
    "Java": (r"\bjava\b",),
    "C++": (r"\bc\+\+\b",),
    "JavaScript": (r"\bjavascript\b", r"\bjs\b"),
    "TypeScript": (r"\btypescript\b",),
    "React": (r"\breact(?:\.js)?\b",),
    "PostgreSQL": (r"\bpostgres(?:ql)?\b",),
    "MongoDB": (r"\bmongodb\b",),
    "Redis": (r"\bredis\b",),
    "Data Engineering": (r"\bdata engineering\b",),
    "Data Analysis": (r"\bdata analysis\b", r"\bdata analytics\b"),
    "Generative AI": (r"\bgenerative ai\b", r"\bgenai\b"),
    "Prompt Engineering": (r"\bprompt engineering\b",),
}

CAREER_TRACKS = (
    "AI/ML Engineering",
    "Data Science & Analytics",
    "Generative AI & LLMs",
    "NLP",
    "Computer Vision",
    "Data Engineering & MLOps",
)

CAREER_TRACK_PATTERNS = {
    "Generative AI & LLMs": (
        r"\bgenerative ai\b|\bgenai\b|\bllms?\b|\blarge language models?\b",
        r"\brag\b|\bretrieval[- ]augmented generation\b|\bprompt engineer(?:ing)?\b",
        r"\blangchain\b|\bagentic ai\b|\bai agents?\b",
    ),
    "NLP": (
        r"\bnlp\b|\bnatural language processing\b|\bcomputational linguistics\b",
        r"\btext classification\b|\btext analytics\b|\btext mining\b",
    ),
    "Computer Vision": (
        r"\bcomputer vision\b|\bvision engineer(?:ing)?\b",
        r"\bobject detection\b|\bimage recognition\b|\bimage processing\b",
    ),
    "Data Engineering & MLOps": (
        r"\bdata engineer(?:ing)?\b|\bmlops\b|\bml platform\b",
        r"\bmodel (?:deployment|serving|infrastructure)\b|\bml infrastructure\b",
        r"\b(?:data|etl|ml) pipelines?\b|\bdata platform\b",
    ),
    "Data Science & Analytics": (
        r"\bdata scientist\b|\bdata science\b|\bdata analyst\b|\bdata analytics\b",
        r"\bbusiness intelligence\b|\bstatistical analyst\b",
    ),
    "AI/ML Engineering": (
        r"\bai/?ml engineer(?:ing)?\b|\bmachine learning engineer(?:ing)?\b",
        r"\bai engineer(?:ing)?\b|\bai trainer\b|\bartificial intelligence\b|"
        r"\bmachine learning\b",
        r"\bdeep learning\b|\bml engineer(?:ing)?\b",
    ),
}

EXPERIENCE_PATTERNS = (
    ("fresher", ("fresher", "new grad", "graduate", "no experience", "entry level", "entry-level")),
    ("0-1 years", ("0-1 years", "0–1 years", "0 to 1 year", "less than 1 year")),
    ("0-2 years", ("0-2 years", "0–2 years", "0 to 2 years")),
    ("1-2 years", ("1-2 years", "1–2 years", "1 to 2 years")),
)

ENTRY_LEVEL_PATTERN = re.compile(
    r"\b(?:fresher|freshers|new[- ]grad(?:uate)?s?|graduates?|junior|trainee|"
    r"associate|entry[- ]level|no (?:prior )?experience)\b",
    re.IGNORECASE,
)
EXPERIENCE_RANGE_PATTERN = re.compile(
    r"\b(?P<minimum>\d+)\s*(?:-|–|to)\s*(?P<maximum>\d+)\s*"
    r"(?:years?|yrs?)\b",
    re.IGNORECASE,
)
EXPERIENCE_NUMBER_PATTERN = re.compile(
    r"\b(?P<years>\d+)(?P<plus>\+)?\s*(?:years?|yrs?)\b",
    re.IGNORECASE,
)
EXPERIENCE_WORD_NUMBER_PATTERN = re.compile(
    r"\b(?:three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s*"
    r"(?:years?|yrs?)\b",
    re.IGNORECASE,
)
EXPERIENCE_OVER_TWO_PATTERN = re.compile(
    r"\b(?:more than|over|in excess of|greater than)\s+(?:2|two)\s*"
    r"(?:years?|yrs?)\b",
    re.IGNORECASE,
)
EXPERIENCE_REQUIREMENT_PATTERN = re.compile(
    r"\b(?P<minimum>\d+)\s*(?:-|–|to)\s*(?P<maximum>\d+)\s*"
    r"(?:years?|yrs?)\b|"
    r"\b(?P<single>\d+)\s*(?P<plus>\+)?\s*(?:years?|yrs?)\b",
    re.IGNORECASE,
)
UP_TO_TWO_YEARS_PATTERN = re.compile(
    r"\b(?:up to|maximum of|no more than|less than)\s+2\s*(?:years?|yrs?)\b",
    re.IGNORECASE,
)


def analyze_experience(title, description="", seniority=""):
    """Classify experience separately from the legacy alert/scoring group."""
    text = normalize_text(" ".join((title or "", description or "", seniority or "")))
    lowered = text.lower()

    def category_for(minimum, maximum, open_ended=False):
        if open_ended:
            if minimum >= 5:
                return "Senior"
            if minimum >= 3:
                return "3–5 Years"
            if minimum >= 2:
                return "2–3 Years"
            return "0–2 Years"
        if minimum >= 5 or maximum > 5:
            return "Senior"
        if maximum <= 1:
            return "0–1 Years"
        if maximum <= 2:
            return "0–2 Years"
        if minimum >= 3:
            return "3–5 Years"
        if minimum >= 2 and maximum <= 3:
            return "2–3 Years"
        if minimum >= 2:
            return "3–5 Years"
        return "2–3 Years"

    if re.search(r"\b(?:intern|internship)\b", lowered):
        return {
            "level": "Internship",
            "requirement": "unspecified",
            "evidence": "Internship title or description",
            "conflict": False,
        }

    matches = []
    for match in EXPERIENCE_REQUIREMENT_PATTERN.finditer(text):
        sentence_start = max(
            (text.rfind(separator, 0, match.start()) for separator in ".!?;\n"),
            default=-1,
        ) + 1
        sentence_end_candidates = [
            position
            for separator in ".!?;\n"
            if (position := text.find(separator, match.end())) >= 0
        ]
        sentence_end = min(sentence_end_candidates, default=len(text))
        preceding = text[sentence_start:match.start()].lower()
        following = text[match.end():sentence_end].lower()
        context = preceding + " " + following
        if re.search(r"\b(?:ago|old|since)\b", context):
            continue
        if match.group("minimum") is not None:
            minimum = int(match.group("minimum"))
            maximum = int(match.group("maximum"))
            evidence = match.group(0)
        else:
            minimum = int(match.group("single"))
            maximum = minimum if not match.group("plus") else 99
            evidence = match.group(0)
            if re.search(r"\b(?:up to|less than|at most|maximum of)\s*$", preceding):
                minimum = 0
        requirement = (
            "preferred"
            if re.search(r"\b(?:preferred|preferably|nice to have|bonus|ideally)\b", context)
            else "required"
        )
        matches.append((minimum, maximum, requirement, evidence))

    required = [item for item in matches if item[2] == "required"]
    selected = required or matches
    conflict = False
    if len(required) > 1:
        first_minimum, first_maximum = required[0][:2]
        conflict = any(
            max(first_minimum, item[0]) > min(first_maximum, item[1])
            for item in required[1:]
        )
    if selected:
        minimum, maximum, requirement, evidence = selected[0]
        level = category_for(minimum, maximum, open_ended=maximum == 99)
        return {
            "level": level,
            "requirement": requirement,
            "evidence": evidence,
            "conflict": conflict,
        }

    title_lower = normalize_text(title).lower()
    for pattern, level in (
        (r"\b(?:trainee|graduate trainee)\b", "Trainee"),
        (r"\b(?:fresher|graduate|new[- ]grad)\b", "Fresher"),
        (r"\bjunior\b", "Junior"),
        (r"\bentry[- ]level\b", "Entry Level"),
        (r"\bassociate\b", "Associate"),
    ):
        if re.search(pattern, title_lower):
            return {
                "level": level,
                "requirement": "required",
                "evidence": "Entry-level wording in title",
                "conflict": False,
            }
    if re.search(
        r"\b(?:fresher|freshers|new[- ]grad(?:uate)?s?|graduate trainee|"
        r"graduates?|entry[- ]level|junior|trainee|associate(?: engineer)?|"
        r"no (?:prior )?experience)\b",
        lowered,
    ):
        return {
            "level": "Fresher / Entry Level",
            "requirement": "required",
            "evidence": "Entry-level wording in title or description",
            "conflict": False,
        }
    if re.search(r"\b(?:senior|lead|principal|staff)\b", (title or "").lower()):
        return {
            "level": "Senior",
            "requirement": "unspecified",
            "evidence": "Senior-level wording in title",
            "conflict": False,
        }
    return {
        "level": "Experience not specified",
        "requirement": "unspecified",
        "evidence": "",
        "conflict": False,
    }


def normalize_url(url):
    """Remove tracking noise while preserving the actual job path and query."""
    if not url:
        return ""

    parts = urlsplit(url.strip())
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return ""

    query = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in TRACKING_PARAMETERS
    ]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query), ""))


def normalize_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def extract_salary(text):
    text = normalize_text(text)
    pattern = re.compile(
        r"(?P<currency>[$€£₹]|USD|EUR|GBP|INR)?\s*"
        r"(?P<low>\d[\d,]*(?:\.\d+)?)\s*"
        r"(?:-|–|to)\s*"
        r"(?:[$€£₹]|USD|EUR|GBP|INR)?\s*"
        r"(?P<high>\d[\d,]*(?:\.\d+)?)\s*"
        r"(?P<period>/\s*(?:year|yr|month|mo)|\s*(?:per\s+year|per\s+month))?",
        re.IGNORECASE,
    )
    match = pattern.search(text)
    if not match:
        return {"min": None, "max": None, "currency": "", "period": ""}

    currency = (match.group("currency") or "").upper().replace("₹", "INR")
    period = normalize_text(match.group("period") or "")
    return {
        "min": float(match.group("low").replace(",", "")),
        "max": float(match.group("high").replace(",", "")),
        "currency": currency,
        "period": period,
    }


def detect_experience(text):
    lowered = normalize_text(text).lower()
    range_match = EXPERIENCE_RANGE_PATTERN.search(lowered)
    if range_match:
        return f'{range_match.group("minimum")}-{range_match.group("maximum")} years'

    years = EXPERIENCE_NUMBER_PATTERN.search(lowered)
    if years and int(years.group("years")) > 2:
        plus = "+" if years.group("plus") else ""
        return f'{years.group("years")}{plus} years'

    for label, patterns in EXPERIENCE_PATTERNS:
        if any(pattern in lowered for pattern in patterns):
            return label
    if UP_TO_TWO_YEARS_PATTERN.search(lowered):
        return "0-2 years"
    if years:
        plus = "+" if years.group("plus") else ""
        return f'{years.group("years")}{plus} years'
    return "Not specified"


def is_fresher_experience(title, description="", seniority=""):
    text = normalize_text(
        " ".join(normalize_text(value) for value in (title, description, seniority))
    )
    if not text:
        return False
    if re.search(
        r"\bnot\s+(?:(?:a|an)\s+)?(?:fresher|entry[- ]level)\b|"
        r"\bnot suitable for (?:freshers?|graduates?|entry[- ]level)\b",
        text,
        re.IGNORECASE,
    ):
        return False
    if EXPERIENCE_OVER_TWO_PATTERN.search(text):
        return False

    for match in EXPERIENCE_RANGE_PATTERN.finditer(text):
        if int(match.group("maximum")) > 2:
            return False

    for match in EXPERIENCE_WORD_NUMBER_PATTERN.finditer(text):
        if not text[match.end():match.end() + 8].lower().startswith(" ago"):
            return False

    for match in EXPERIENCE_NUMBER_PATTERN.finditer(text):
        years = int(match.group("years"))
        if years > 2 or (years == 2 and match.group("plus")):
            following_text = text[match.end():match.end() + 8].lower()
            if not following_text.startswith(" ago"):
                return False

    if ENTRY_LEVEL_PATTERN.search(text):
        if (
            re.search(
                r"\bgraduates?\s+(?:degree|studies|program|qualification)\b",
                text,
                re.IGNORECASE,
            )
            and not re.search(
                r"\b(?:fresher|new[- ]grad(?:uate)?|junior|entry[- ]level|no (?:prior )?experience)\b",
                text,
                re.IGNORECASE,
            )
        ):
            return False
        return True

    return bool(EXPERIENCE_RANGE_PATTERN.search(text)) or bool(
        UP_TO_TWO_YEARS_PATTERN.search(text)
    ) or bool(
        re.search(
            r"\b(?:0|1|2)(?:\+)?\s*(?:years?|yrs?)\s+"
            r"(?:of\s+)?(?:relevant\s+)?experience\b",
            text,
            re.IGNORECASE,
        )
    )


def is_fully_remote(title, description="", location="", remote=None):
    if isinstance(location, (list, tuple)):
        location = " ".join(normalize_text(value) for value in location)
    text = normalize_text(
        " ".join(normalize_text(value) for value in (title, description, location))
    )
    lowered = text.lower()
    office_visits = re.search(
        r"\b(?:occasional|periodic|monthly|quarterly|regular|required|mandatory)\s+"
        r"(?:office|in[- ]person|on[- ]site)\s+(?:visits?|days?|attendance)\b|"
        r"\b(?:office|in[- ]person|on[- ]site)\s+(?:visits?|days?|attendance)\b",
        lowered,
    )
    if office_visits:
        context = lowered[max(0, office_visits.start() - 24):office_visits.end() + 36]
        if not re.search(r"\boptional(?:ly)?\b", context):
            return False
    required_office = re.search(
        r"\b(?:must|required|mandatory)\b.{0,40}"
        r"\b(?:office|in[- ]person|on[- ]site)\b|"
        r"\b(?:office|in[- ]person|on[- ]site)\b.{0,40}"
        r"\b(?:required|mandatory)\b",
        lowered,
    )
    if required_office:
        context = lowered[max(0, required_office.start() - 24):required_office.end() + 36]
        if not re.search(r"\boptional(?:ly)?\b", context):
            return False
    if re.search(
        r"\b(?:hybrid|on[- ]?site|office[- ]based|in[- ]office|"
        r"part(?:ly|ially) remote|not (?:fully )?remote|"
        r"remote (?:is )?(?:optional|an option)|"
        r"days in (?:the )?office|"
        r"(?:mandatory|required|must)\s+(?:office|in[- ]person|on[- ]site)|"
        r"(?:office|in[- ]person|on[- ]site)\s+(?:attendance|visits?)\s+"
        r"(?:is\s+)?(?:mandatory|required)|"
        r"required\s+(?:to\s+)?(?:travel|visit)\s+to\s+(?:the\s+)?office)\b",
        lowered,
    ):
        return False
    if isinstance(remote, str):
        remote_value = remote.strip().lower()
        if remote_value in {"false", "no", "0", "hybrid", "onsite", "on-site"}:
            return False
        if remote_value in {"true", "yes", "1", "remote", "fully remote"}:
            return True
    if remote is False:
        return False
    if remote is True:
        return True
    title_remote = bool(re.search(r"\bremote\b|fully distributed", (title or "").lower()))
    location_remote = bool(
        re.search(r"\bremote\b|worldwide|anywhere|global", normalize_text(location).lower())
    )
    description_explicit_remote = bool(
        re.search(
            r"\b(?:fully remote|remote[- ]first|remote work|"
            r"this (?:role|position|job) is remote|work from anywhere|"
            r"work from home)\b",
            normalize_text(description).lower(),
        )
    )
    return title_remote or location_remote or description_explicit_remote


def india_eligibility_status(description="", location="", location_restrictions=""):
    def location_text(value):
        if isinstance(value, (list, tuple)):
            return " ".join(normalize_text(item) for item in value)
        return normalize_text(value)

    structured_location = normalize_text(
        f"{location_text(location)} {location_text(location_restrictions)}"
    ).lower()
    description = normalize_text(description).lower()

    negative_patterns = (
        r"\b(?:not|excluding|except|outside)\s+(?:eligible\s+)?(?:for\s+)?india\b",
        r"\bindia\s+(?:is\s+)?(?:not eligible|excluded|unsupported|unavailable)\b",
        r"\b(?:not open|not available|not accepting)\s+(?:to\s+)?(?:applicants|candidates)?\s*(?:from|in)?\s*india\b",
        r"\bnot\s+(?:eligible|open|available|accepting)\b.{0,40}\bindia\b",
        r"\b(?:requires?|must have|need(?:s)?)\s+(?:a\s+)?"
        r"(?:valid\s+)?(?:us|u\.s\.|usa|united states|eu|european union)"
        r"\s+(?:work\s+)?(?:authorization|authorisation|work permit)\b",
        r"\b(?:us|u\.s\.|usa|united states|eu|european union)"
        r"\s+(?:work\s+)?(?:authorization|authorisation|work permit)\s+"
        r"(?:is\s+)?(?:required|mandatory|necessary)\b",
        r"\b(?:authorized|authorised)\s+to\s+work\s+in\s+"
        r"(?:the\s+)?(?:us|u\.s\.|usa|united states|eu|european union)\b",
    )
    location_restriction_patterns = (
        r"\b(?:remote\s*[-–:]?\s*)?(?:us|usa|united states|canada|uk|"
        r"united kingdom|europe|eu|australia|new zealand)\s+only\b",
        r"\bonly\s+(?:from|in|based in)\s+(?:the\s+)?"
        r"(?:us|usa|united states|canada|uk|united kingdom|europe|eu|"
        r"australia|new zealand)\b",
        r"\bmust be based in (?:the\s+)?"
        r"(?:us|usa|united states|canada|uk|united kingdom|europe|eu|"
        r"australia|new zealand)\b",
    )
    if any(
        re.search(pattern, text)
        for text in (structured_location, description)
        for pattern in negative_patterns + location_restriction_patterns
    ):
        return INELIGIBLE_INDIA

    if mentions_india(structured_location):
        return ELIGIBLE_INDIA

    india_acceptance_patterns = (
        r"\b(?:based|located|residing|living)\s+in\s+india\b",
        r"\bwork(?:ing)?\s+from\s+india\b",
        r"\bindia[- ]based\b",
        r"\bindia\s+(?:eligible|only|accepted|allowed)\b",
        r"\b(?:hiring|recruiting)\s+(?:in|from)\s+india\b",
        r"\b(?:eligible|open|available|accepting)\s+(?:to\s+)?"
        r"(?:applicants|candidates|employees|workers|talent)?\s*"
        r"(?:from|in)?\s*india\b",
        r"\b(?:applicants|candidates|employees|workers|talent)\s+"
        r"(?:must be|should be|can be|based|located|residing|living)?\s*"
        r"(?:from|in)?\s*india\b",
    )
    if any(re.search(pattern, description) for pattern in india_acceptance_patterns):
        return ELIGIBLE_INDIA

    has_worldwide_scope = re.search(
        r"\b(?:worldwide|anywhere|global(?:ly)?)\b",
        structured_location,
    )
    if not has_worldwide_scope:
        has_worldwide_scope = re.search(
            r"\b(?:remote[- ](?:worldwide|global)|"
            r"work from anywhere|anywhere in the world|"
            r"applicants? (?:accepted|eligible|welcome) worldwide)\b",
            description,
        )
    if has_worldwide_scope:
        return ELIGIBLE_INDIA

    remote_region_restriction = re.search(
        r"\bremote\s*(?:[-–:(]\s*)?(?:in\s+)?(?:the\s+)?"
        r"(?:us|usa|united states|canada|uk|united kingdom|europe|eu|"
        r"australia|new zealand)\b",
        structured_location + " " + description,
    )
    if remote_region_restriction:
        return INELIGIBLE_INDIA

    has_restricted_region = re.search(
        r"\b(?:us|usa|u\.s\.|united states|canada|uk|united kingdom|"
        r"europe|eu|australia|new zealand)\b",
        structured_location,
    )
    if structured_location and has_restricted_region:
        return INELIGIBLE_INDIA
    return UNKNOWN_ELIGIBILITY


def is_india_eligible(description="", location="", location_restrictions=""):
    return india_eligibility_status(
        description, location, location_restrictions
    ) == ELIGIBLE_INDIA


def normalize_india_eligibility_status(value):
    normalized = normalize_text(value).upper()
    aliases = {
        "ELIGIBLE": ELIGIBLE_INDIA,
        ELIGIBLE_INDIA: ELIGIBLE_INDIA,
        "INELIGIBLE": INELIGIBLE_INDIA,
        INELIGIBLE_INDIA: INELIGIBLE_INDIA,
        "UNKNOWN": UNKNOWN_ELIGIBILITY,
        UNKNOWN_ELIGIBILITY: UNKNOWN_ELIGIBILITY,
        "": UNKNOWN_ELIGIBILITY,
    }
    return aliases.get(normalized, UNKNOWN_ELIGIBILITY)


def mentions_india(text):
    """Match India or Indian without treating Indiana or Indianapolis as India."""
    return bool(re.search(r"\bindia(?:n)?\b", normalize_text(text), re.IGNORECASE))


def detect_location(text):
    lowered = normalize_text(text).lower()
    if "worldwide" in lowered or "anywhere" in lowered:
        return "Worldwide"
    if re.search(r"\b(us|usa|united states|u\.s\.)\b", lowered):
        return "US"
    if mentions_india(lowered):
        return "India"
    if any(region in lowered for region in ("europe", "european union", "eu only")):
        return "Europe"
    if "remote" in lowered:
        return "Remote"
    return "Not specified"


def extract_skills(text):
    lowered = normalize_text(text).lower()
    return [
        skill
        for skill in SKILLS
        if any(re.search(pattern, lowered, re.IGNORECASE) for pattern in SKILL_ALIASES[skill])
    ]


def dedupe_key(title, company=""):
    role = re.sub(r"[^a-z0-9]+", " ", normalize_text(title).lower()).strip()
    organization = re.sub(r"[^a-z0-9]+", " ", normalize_text(company).lower()).strip()
    return f"{organization}|{role}" if organization else f"|{role}"


def classify_career_track(title, description=""):
    title_text = normalize_text(title).lower()
    description_text = normalize_text(description).lower()
    for track, patterns in CAREER_TRACK_PATTERNS.items():
        if any(re.search(pattern, title_text, re.IGNORECASE) for pattern in patterns):
            return track
    for track, patterns in CAREER_TRACK_PATTERNS.items():
        if any(
            re.search(pattern, description_text, re.IGNORECASE) for pattern in patterns
        ):
            return track
    return ""


def score_job(
    title,
    description,
    company="",
    location="",
    salary="",
    india_eligible=False,
    career_track="",
    experience_level="",
    published="",
):
    if isinstance(location, (list, tuple)):
        location = ", ".join(normalize_text(value) for value in location)
    text = " ".join((title, description))
    skills = extract_skills(text)
    career_track = career_track or classify_career_track(title, description)
    score = 25 if career_track in CAREER_TRACKS else 0
    score += min(25, len(skills) * 5)
    level = experience_level or analyze_experience(title, description)["level"]
    if level in {
        "Fresher", "Fresher / Entry Level", "Trainee", "Junior", "Entry Level",
        "Associate", "Internship", "0–1 Years", "0–2 Years",
    } or is_fresher_experience(title, description):
        score += 20
    if india_eligible:
        score += 15
    if career_track and (
        re.search(r"\b(?:ai|ml|machine learning|artificial intelligence|data|llm|"
                  r"language model|nlp|vision|model|analytics)\b",
                  normalize_text(description), re.IGNORECASE)
        or skills
    ):
        score += 10
    if published:
        try:
            if isinstance(published, (int, float)) or str(published).isdigit():
                posted_at = datetime.fromtimestamp(float(published), tz=timezone.utc)
            else:
                posted_at = datetime.fromisoformat(str(published).replace("Z", "+00:00"))
                if posted_at.tzinfo is None:
                    posted_at = posted_at.replace(tzinfo=timezone.utc)
            age = datetime.now(timezone.utc) - posted_at
            if timedelta(0) <= age <= timedelta(days=7):
                score += 5
        except (OverflowError, OSError, TypeError, ValueError):
            pass

    return {
        "score": min(score, 100),
        "match": "High" if score >= 70 else "Medium" if score >= 40 else "Low",
        "skills": skills,
        "experience": detect_experience(text),
        "location": detect_location(text),
        "salary": extract_salary(salary or description),
        "dedupe_key": dedupe_key(title, company),
    }


def connect_database(path=DB_PATH):
    connection = sqlite3.connect(path, timeout=30)
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection


def initialize_database(path=DB_PATH):
    connection = connect_database(path)
    try:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dedupe_key TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                company TEXT,
                source TEXT,
                listing_url TEXT NOT NULL,
                application_url TEXT,
                location TEXT,
                description TEXT NOT NULL DEFAULT '',
                experience TEXT,
                salary TEXT,
                skills TEXT,
                score INTEGER,
                published_at TEXT,
                closing_at TEXT,
                remote_status TEXT NOT NULL DEFAULT 'unknown',
                employment_type TEXT NOT NULL DEFAULT '',
                india_eligibility TEXT NOT NULL DEFAULT 'UNKNOWN_ELIGIBILITY',
                employment_category TEXT NOT NULL DEFAULT 'unknown',
                career_track TEXT NOT NULL DEFAULT '',
                experience_group TEXT NOT NULL DEFAULT 'unknown',
                experience_level TEXT NOT NULL DEFAULT 'Experience not specified',
                experience_requirement TEXT NOT NULL DEFAULT 'unspecified',
                experience_evidence TEXT NOT NULL DEFAULT '',
                experience_conflict INTEGER NOT NULL DEFAULT 0,
                company_verification TEXT NOT NULL DEFAULT 'Unverified',
                application_verified INTEGER NOT NULL DEFAULT 0,
                notified_at TEXT,
                last_seen_at TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS job_observations (
                job_id INTEGER NOT NULL,
                observed_date TEXT NOT NULL,
                is_new INTEGER NOT NULL DEFAULT 0,
                skills TEXT NOT NULL DEFAULT '',
                experience_group TEXT NOT NULL DEFAULT 'unknown',
                remote_status TEXT NOT NULL DEFAULT 'unknown',
                india_eligibility TEXT NOT NULL DEFAULT 'UNKNOWN_ELIGIBILITY',
                employment_category TEXT NOT NULL DEFAULT 'unknown',
                career_track TEXT NOT NULL DEFAULT '',
                PRIMARY KEY (job_id, observed_date),
                FOREIGN KEY(job_id) REFERENCES jobs(id)
            );
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'Saved',
                application_date TEXT,
                notes TEXT,
                follow_up_date TEXT,
                interview_notes TEXT,
                FOREIGN KEY(job_id) REFERENCES jobs(id)
            );
            CREATE TABLE IF NOT EXISTS news (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                source TEXT,
                summary TEXT,
                importance INTEGER DEFAULT 0,
                published_at TEXT,
                content_hash TEXT,
                digest_sent_at TEXT,
                category TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS collection_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                engine TEXT NOT NULL,
                source TEXT NOT NULL,
                success INTEGER NOT NULL,
                items INTEGER NOT NULL DEFAULT 0,
                error TEXT,
                started_at TEXT NOT NULL,
                completed_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS daily_reports (
                report_date TEXT NOT NULL,
                report_type TEXT NOT NULL,
                sent_at TEXT NOT NULL,
                PRIMARY KEY (report_date, report_type)
            );
            CREATE TABLE IF NOT EXISTS telegram_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_user_id INTEGER NOT NULL UNIQUE,
                chat_id INTEGER NOT NULL,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                unsubscribed_at TEXT
            );
            CREATE TABLE IF NOT EXISTS user_preferences (
                user_id INTEGER PRIMARY KEY,
                desired_skills TEXT NOT NULL DEFAULT '',
                location TEXT NOT NULL DEFAULT '',
                experience_level TEXT NOT NULL DEFAULT '',
                desired_tracks TEXT NOT NULL DEFAULT '',
                remote_status TEXT NOT NULL DEFAULT 'fully_remote',
                india_eligibility TEXT NOT NULL DEFAULT '',
                alerts_enabled INTEGER NOT NULL DEFAULT 1,
                llm_enabled INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(user_id) REFERENCES telegram_users(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS user_saved_jobs (
                user_id INTEGER NOT NULL,
                job_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'Saved',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (user_id, job_id),
                FOREIGN KEY(user_id) REFERENCES telegram_users(id) ON DELETE CASCADE,
                FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS notification_outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                dedupe_key TEXT NOT NULL,
                chat_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                reply_markup TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0,
                next_attempt_at TEXT NOT NULL,
                last_error TEXT,
                created_at TEXT NOT NULL,
                sent_at TEXT,
                UNIQUE(user_id, dedupe_key),
                FOREIGN KEY(user_id) REFERENCES telegram_users(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS telegram_updates (
                update_id INTEGER PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'processing',
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS telegram_runtime_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS intelligence_content (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                module TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL DEFAULT '',
                body TEXT NOT NULL DEFAULT '',
                source_url TEXT,
                source_name TEXT,
                published_at TEXT,
                content_hash TEXT NOT NULL,
                quality_score INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'candidate',
                created_at TEXT NOT NULL,
                published_at_utc TEXT,
                UNIQUE(module, content_hash)
            );
            CREATE TABLE IF NOT EXISTS learning_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic_key TEXT NOT NULL,
                module TEXT NOT NULL,
                title TEXT NOT NULL,
                difficulty INTEGER NOT NULL DEFAULT 1,
                covered_at TEXT NOT NULL,
                UNIQUE(topic_key)
            );
            CREATE TABLE IF NOT EXISTS intelligence_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                module TEXT NOT NULL,
                success INTEGER NOT NULL,
                candidates INTEGER NOT NULL DEFAULT 0,
                published INTEGER NOT NULL DEFAULT 0,
                error TEXT,
                started_at TEXT NOT NULL,
                completed_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_jobs_priority
                ON jobs (score DESC, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_news_priority
                ON news (importance DESC, published_at DESC);
            CREATE INDEX IF NOT EXISTS idx_jobs_notified
                ON jobs (dedupe_key, notified_at);
            CREATE INDEX IF NOT EXISTS idx_notification_outbox_pending
                ON notification_outbox (status, next_attempt_at, id);
            CREATE INDEX IF NOT EXISTS idx_intelligence_module_status
                ON intelligence_content (module, status, quality_score DESC);
            """
        )
        connection.execute("DROP TABLE IF EXISTS daily_skill_metrics")
        connection.execute("DROP TABLE IF EXISTS daily_skill_combinations")
        job_columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
        job_migrations = {
            "description": "TEXT NOT NULL DEFAULT ''",
            "closing_at": "TEXT",
            "remote_status": "TEXT NOT NULL DEFAULT 'unknown'",
            "employment_type": "TEXT NOT NULL DEFAULT ''",
            "india_eligibility": "TEXT NOT NULL DEFAULT 'UNKNOWN_ELIGIBILITY'",
            "employment_category": "TEXT NOT NULL DEFAULT 'unknown'",
            "career_track": "TEXT NOT NULL DEFAULT ''",
            "experience_group": "TEXT NOT NULL DEFAULT 'unknown'",
            "experience_level": "TEXT NOT NULL DEFAULT 'Experience not specified'",
            "experience_requirement": "TEXT NOT NULL DEFAULT 'unspecified'",
            "experience_evidence": "TEXT NOT NULL DEFAULT ''",
            "experience_conflict": "INTEGER NOT NULL DEFAULT 0",
            "company_verification": "TEXT NOT NULL DEFAULT 'Unverified'",
            "application_verified": "INTEGER NOT NULL DEFAULT 0",
            "notified_at": "TEXT",
            "last_seen_at": "TEXT",
        }
        for column, definition in job_migrations.items():
            if column not in job_columns:
                connection.execute(f"ALTER TABLE jobs ADD COLUMN {column} {definition}")
        observation_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(job_observations)")
        }
        observation_migrations = {
            "skills": "TEXT NOT NULL DEFAULT ''",
            "experience_group": "TEXT NOT NULL DEFAULT 'unknown'",
            "remote_status": "TEXT NOT NULL DEFAULT 'unknown'",
            "india_eligibility": "TEXT NOT NULL DEFAULT 'UNKNOWN_ELIGIBILITY'",
            "employment_category": "TEXT NOT NULL DEFAULT 'unknown'",
            "career_track": "TEXT NOT NULL DEFAULT ''",
        }
        for column, definition in observation_migrations.items():
            if column not in observation_columns:
                connection.execute(
                    f"ALTER TABLE job_observations ADD COLUMN {column} {definition}"
                )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_jobs_india_eligibility "
            "ON jobs (india_eligibility)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_job_observations_india_eligibility "
            "ON job_observations (india_eligibility)"
        )
        preference_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(user_preferences)")
        }
        if "desired_tracks" not in preference_columns:
            connection.execute(
                "ALTER TABLE user_preferences ADD COLUMN desired_tracks TEXT NOT NULL DEFAULT ''"
            )
        for table in ("jobs", "job_observations", "user_preferences"):
            table_columns = {
                row[1] for row in connection.execute(f"PRAGMA table_info({table})")
            }
            if "india_eligibility" in table_columns:
                connection.execute(
                    f"""
                    UPDATE {table}
                    SET india_eligibility = CASE lower(india_eligibility)
                        WHEN 'eligible' THEN ?
                        WHEN 'eligible_india' THEN ?
                        WHEN 'ineligible' THEN ?
                        WHEN 'ineligible_india' THEN ?
                        ELSE ?
                    END
                    WHERE india_eligibility IN
                        ('eligible', 'eligible_india', 'ineligible', 'ineligible_india',
                         'unknown', 'unknown_eligibility')
                    """,
                    (
                        ELIGIBLE_INDIA,
                        ELIGIBLE_INDIA,
                        INELIGIBLE_INDIA,
                        INELIGIBLE_INDIA,
                        UNKNOWN_ELIGIBILITY,
                    ),
                )
        if "snapshot_version" in observation_columns:
            connection.execute(
                "ALTER TABLE job_observations DROP COLUMN snapshot_version"
            )
        news_columns = {row[1] for row in connection.execute("PRAGMA table_info(news)")}
        if "content_hash" not in news_columns:
            connection.execute("ALTER TABLE news ADD COLUMN content_hash TEXT")
        if "digest_sent_at" not in news_columns:
            connection.execute("ALTER TABLE news ADD COLUMN digest_sent_at TEXT")
        if "category" not in news_columns:
            connection.execute("ALTER TABLE news ADD COLUMN category TEXT")
        if "notified_at" not in news_columns:
            connection.execute("ALTER TABLE news ADD COLUMN notified_at TEXT")
        connection.commit()
    finally:
        connection.close()


def save_job(job, path=DB_PATH):
    initialize_database(path)
    connection = connect_database(path)
    try:
        job["india_eligibility"] = normalize_india_eligibility_status(
            job.get("india_eligibility")
        )
        dedupe_key = job["analysis"]["dedupe_key"]
        listing_url = normalize_url(job.get("link", ""))
        application_url = normalize_url(job.get("application_link", ""))
        now = datetime.now(timezone.utc)
        local_date = now.astimezone(INDIA_TIMEZONE).date().isoformat()
        existing = connection.execute(
            """
            SELECT id, dedupe_key, skills
            FROM jobs
            WHERE dedupe_key = ?
               OR listing_url = NULLIF(?, '')
               OR listing_url = NULLIF(?, '')
               OR application_url = NULLIF(?, '')
               OR application_url = NULLIF(?, '')
            ORDER BY CASE WHEN dedupe_key = ? THEN 0 ELSE 1 END
            LIMIT 1
            """,
            (
                dedupe_key,
                listing_url,
                application_url,
                listing_url,
                application_url,
                dedupe_key,
            ),
        ).fetchone()
        if existing:
            dedupe_key = existing[1]
            job["analysis"]["dedupe_key"] = dedupe_key
            existing_skills = [skill.strip() for skill in (existing[2] or "").split(",") if skill.strip()]
            job["analysis"]["skills"] = list(
                dict.fromkeys(existing_skills + job["analysis"]["skills"])
            )
        location = job.get("location") or job.get("location_restrictions") or ""
        if isinstance(location, (list, tuple)):
            location = ", ".join(normalize_text(value) for value in location)
        location = normalize_text(location) or "Not specified"
        salary = normalize_text(job.get("salary", ""))
        salary_data = job["analysis"]["salary"]
        if not salary and salary_data.get("min") is not None:
            salary = (
                f'{salary_data["currency"]} {salary_data["min"]:,.0f}-'
                f'{salary_data["max"]:,.0f} {salary_data["period"]}'
            ).strip()
        connection.execute(
            """
            INSERT INTO jobs
            (dedupe_key, title, company, source, listing_url, application_url,
             location, description, experience, salary, skills, score, published_at, closing_at,
            remote_status, employment_type, india_eligibility, employment_category, career_track, experience_group,
             experience_level, experience_requirement, experience_evidence, experience_conflict,
             company_verification, application_verified, last_seen_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(dedupe_key) DO UPDATE SET
              application_url=COALESCE(NULLIF(excluded.application_url, ''), jobs.application_url),
              description=CASE
                WHEN excluded.description = '' THEN jobs.description
                ELSE excluded.description
              END,
              score=excluded.score,
              source=CASE
                WHEN instr('|' || jobs.source || '|', '|' || excluded.source || '|') > 0
                THEN jobs.source
                ELSE jobs.source || '|' || excluded.source
              END,
              location=CASE
                WHEN excluded.location = 'Not specified' THEN jobs.location
                ELSE excluded.location
              END,
              experience=CASE
                WHEN excluded.experience = 'Not specified' THEN jobs.experience
                ELSE excluded.experience
              END,
              salary=COALESCE(NULLIF(excluded.salary, ''), jobs.salary),
              skills=COALESCE(NULLIF(excluded.skills, ''), jobs.skills),
              remote_status=CASE
                WHEN excluded.remote_status = 'unknown' THEN jobs.remote_status
                ELSE excluded.remote_status
              END,
              employment_type=COALESCE(NULLIF(excluded.employment_type, ''), jobs.employment_type),
              india_eligibility=CASE
                WHEN excluded.india_eligibility = 'UNKNOWN_ELIGIBILITY' THEN jobs.india_eligibility
                ELSE excluded.india_eligibility
              END,
              employment_category=CASE
                WHEN excluded.employment_category = 'unknown' THEN jobs.employment_category
                ELSE excluded.employment_category
              END,
              career_track=CASE
                WHEN excluded.career_track = '' THEN jobs.career_track
                ELSE excluded.career_track
              END,
              experience_group=CASE
                WHEN excluded.experience_group = 'unknown' THEN jobs.experience_group
                ELSE excluded.experience_group
              END,
              experience_level=CASE
                WHEN excluded.experience_level = 'Experience not specified' THEN jobs.experience_level
                ELSE excluded.experience_level
              END,
              experience_requirement=CASE
                WHEN excluded.experience_requirement = 'unspecified' THEN jobs.experience_requirement
                ELSE excluded.experience_requirement
              END,
              experience_evidence=CASE
                WHEN excluded.experience_evidence = '' THEN jobs.experience_evidence
                ELSE excluded.experience_evidence
              END,
              experience_conflict=MAX(jobs.experience_conflict, excluded.experience_conflict),
              last_seen_at=excluded.last_seen_at,
              published_at=COALESCE(NULLIF(jobs.published_at, ''), excluded.published_at),
              closing_at=COALESCE(NULLIF(jobs.closing_at, ''), excluded.closing_at)
            """,
            (
                job["analysis"]["dedupe_key"],
                job.get("title", ""),
                job.get("company", ""),
                job.get("source", ""),
                listing_url,
                application_url,
                location,
                normalize_text(job.get("summary", "")),
                job["analysis"]["experience"],
                salary,
                ", ".join(job["analysis"]["skills"]),
                job["analysis"]["score"],
                job.get("published", ""),
                job.get("closing", ""),
                job.get("remote_status", "unknown"),
                job.get("employment_type", ""),
                normalize_india_eligibility_status(job.get("india_eligibility")),
                job.get("employment_category", "unknown"),
                job.get("career_track", ""),
                job.get("experience_group", "unknown"),
                job.get("experience_level", "Experience not specified"),
                job.get("experience_requirement", "unspecified"),
                job.get("experience_evidence", ""),
                int(bool(job.get("experience_conflict", False))),
                job.get("company_verification", "Unverified"),
                int(bool(job.get("application_verified", False))),
                now.isoformat(),
                now.isoformat(),
            ),
        )
        persisted = connection.execute(
            """
            SELECT id, skills, experience_group, remote_status,
                   india_eligibility, employment_category, career_track
            FROM jobs WHERE dedupe_key = ?
            """,
            (dedupe_key,),
        ).fetchone()
        job_id = persisted[0]
        is_new = existing is None
        connection.execute(
            """
            INSERT INTO job_observations
            (job_id, observed_date, is_new, skills, experience_group, remote_status,
             india_eligibility, employment_category, career_track)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_id, observed_date) DO UPDATE SET
              skills=excluded.skills,
              experience_group=excluded.experience_group,
              remote_status=excluded.remote_status,
              india_eligibility=excluded.india_eligibility,
              employment_category=excluded.employment_category,
              career_track=excluded.career_track
            """,
            (
                job_id,
                local_date,
                int(is_new),
                persisted[1] or "",
                persisted[2] or "unknown",
                persisted[3] or "unknown",
                persisted[4] or UNKNOWN_ELIGIBILITY,
                persisted[5] or "unknown",
                persisted[6] or "",
            ),
        )
        connection.commit()
        return is_new
    finally:
        connection.close()


def is_known_job(dedupe_key, path=DB_PATH):
    initialize_database(path)
    connection = connect_database(path)
    try:
        row = connection.execute(
            "SELECT 1 FROM jobs WHERE dedupe_key = ? LIMIT 1",
            (dedupe_key,),
        ).fetchone()
    finally:
        connection.close()
    return row is not None


def has_job_alerted(dedupe_key, path=DB_PATH):
    initialize_database(path)
    connection = connect_database(path)
    try:
        row = connection.execute(
            "SELECT 1 FROM jobs WHERE dedupe_key = ? AND notified_at IS NOT NULL LIMIT 1",
            (dedupe_key,),
        ).fetchone()
    finally:
        connection.close()
    return row is not None


def mark_job_alerted(dedupe_key, path=DB_PATH):
    initialize_database(path)
    connection = connect_database(path)
    try:
        connection.execute(
            "UPDATE jobs SET notified_at = ? WHERE dedupe_key = ?",
            (datetime.now(timezone.utc).isoformat(), dedupe_key),
        )
        connection.commit()
    finally:
        connection.close()


def record_collection_run(engine, source, success, items=0, error="", path=DB_PATH):
    initialize_database(path)
    now = datetime.now(timezone.utc).isoformat()
    connection = connect_database(path)
    try:
        connection.execute(
            """
            INSERT INTO collection_runs
            (engine, source, success, items, error, started_at, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (engine, source, int(bool(success)), items, error[:500], now, now),
        )
        connection.commit()
    finally:
        connection.close()


def create_application(job_id, path=DB_PATH):
    """Track one application per job. Repeat saves return the existing record."""
    initialize_database(path)
    connection = connect_database(path)
    try:
        existing = connection.execute(
            "SELECT id FROM applications WHERE job_id = ? ORDER BY id LIMIT 1",
            (job_id,),
        ).fetchone()
        if existing:
            return existing[0]
        cursor = connection.execute(
            "INSERT INTO applications (job_id) VALUES (?)",
            (job_id,),
        )
        connection.commit()
        return cursor.lastrowid
    finally:
        connection.close()
