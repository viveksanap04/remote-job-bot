import hashlib
import json
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import certifi
import feedparser
import requests

from career_engine import DB_PATH, INDIA_TIMEZONE, connect_database, initialize_database
from telegram_utils import send_telegram_message


QUALITY_WEIGHTS = {
    "technical_importance": 20,
    "industry_relevance": 15,
    "research_novelty": 15,
    "practical_usefulness": 15,
    "learning_value": 15,
    "source_credibility": 10,
    "timeliness": 5,
    "uniqueness": 5,
}
QUALITY_THRESHOLD = int(os.getenv("INTELLIGENCE_QUALITY_THRESHOLD", "70"))

AI_NEWS_SOURCES = (
    ("OpenAI", "https://openai.com/news/rss.xml"),
    ("Google DeepMind", "https://deepmind.google/blog/rss.xml"),
    ("Hugging Face", "https://huggingface.co/blog/feed.xml"),
    ("NVIDIA", "https://developer.nvidia.com/blog/feed/"),
    ("Microsoft Research", "https://www.microsoft.com/en-us/research/feed/"),
)

PAPER_SOURCES = (
    ("arXiv CS.AI", "https://export.arxiv.org/rss/cs.AI"),
    ("arXiv ML", "https://export.arxiv.org/rss/cs.LG"),
)

AI_TOOL_SOURCES = (
    ("Hugging Face", "https://huggingface.co/blog/feed.xml"),
)

MODEL_SOURCES = (
    ("Hugging Face", "https://huggingface.co/blog/feed.xml"),
)

INDUSTRY_SOURCES = (
    ("Google Research", "https://research.google/blog/rss/"),
)

SAFETY_SOURCES = (
    ("Anthropic News", "https://www.anthropic.com/news"),
)

TECHNOLOGY_RADAR_SOURCES = (
    ("Microsoft Research", "https://www.microsoft.com/en-us/research/feed/"),
)

STARTUP_RADAR_SOURCES = (
    ("Hugging Face", "https://huggingface.co/blog/feed.xml"),
)

CONCEPTS = (
    ("transformer-attention", "Transformer Attention", "Scaled dot-product attention, Q/K/V projections, and why attention replaces recurrence."),
    ("rag-retrieval", "Retrieval-Augmented Generation", "Dense/sparse retrieval, grounding, reranking, and evidence quality."),
    ("lstm-gru", "LSTM and GRU", "Gating mechanisms for sequential state and the vanishing-gradient problem."),
    ("agent-planning", "Agent Planning and Tool Use", "State, goals, tool contracts, planning, memory, and failure recovery."),
    ("model-evaluation", "Production Model Evaluation", "Task-specific metrics, calibration, drift, slices, and leakage."),
)

CHALLENGES = (
    ("rag-evaluator", "RAG System Reliability Challenge", "Build a RAG evaluator that detects unsupported answers and retrieval misses."),
    ("agent-recovery", "Agent Failure Recovery Challenge", "Implement a tool-using agent with bounded retries and audit-safe tool policies."),
    ("multimodal-index", "Multimodal Retrieval Challenge", "Index images and text, retrieve evidence, and report modality-specific failures."),
)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def normalize_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def content_hash(module, title, url="", summary=""):
    text = normalize_text(f"{module}|{title}|{url}|{summary}").lower()
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def score_candidate(title, summary, source="", module="ai_news"):
    text = normalize_text(f"{title} {summary}").lower()
    technical = 20 if re.search(r"\b(model|paper|benchmark|agent|rag|transformer|llm|inference|training)\b", text) else 8
    industry = 15 if re.search(r"\b(company|industry|adoption|startup|funding|partnership|acquisition)\b", text) else 7
    novelty = 12 if re.search(r"\b(new|launch|release|breakthrough|open-source|state.of.the.art)\b", text) else 6
    practical = 12 if re.search(r"\b(github|api|framework|tool|deployment|production|implementation)\b", text) else 6
    learning = 12 if module in {"research_paper", "concept", "challenge"} else 8
    credibility = 10 if source and not re.search(r"(clickbait|unknown|anonymous)", source.lower()) else 4
    timeliness = 5
    uniqueness = 5
    dimensions = {
        "technical_importance": technical,
        "industry_relevance": industry,
        "research_novelty": novelty,
        "practical_usefulness": practical,
        "learning_value": learning,
        "source_credibility": credibility,
        "timeliness": timeliness,
        "uniqueness": uniqueness,
    }
    total = sum(dimensions.values())
    return min(100, total), dimensions


def fetch_rss(source, url):
    last_error = None
    for attempt in range(3):
        try:
            response = requests.get(url, timeout=20, headers={"User-Agent": "AIIntelligenceBot/2.0"},
                                    verify=certifi.where())
            response.raise_for_status()
            feed = feedparser.parse(response.content)
            if feed.bozo and not feed.entries:
                raise ValueError("invalid RSS feed")
            return [
                {
                    "title": normalize_text(entry.get("title")),
                    "summary": normalize_text(entry.get("summary") or entry.get("description")),
                    "url": normalize_text(entry.get("link")),
                    "source": source,
                    "published": entry.get("published") or entry.get("updated") or "",
                }
                for entry in feed.entries[:30]
                if entry.get("title") and entry.get("link")
            ]
        except (requests.RequestException, ValueError) as error:
            last_error = error
            if attempt < 2:
                time.sleep(2 ** attempt)
    raise RuntimeError(f"Unable to fetch {source}: {last_error}")


def store_candidate(connection, module, candidate):
    title = normalize_text(candidate["title"])
    summary = normalize_text(candidate.get("summary"))
    url = normalize_text(candidate.get("url"))
    if not title:
        return None
    digest = content_hash(module, title, url, summary)
    score, dimensions = score_candidate(title, summary, candidate.get("source", ""), module)
    try:
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO intelligence_content
            (module, title, summary, body, source_url, source_name, published_at,
             content_hash, quality_score, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'candidate', ?)
            """,
            (
                module,
                title,
                summary,
                candidate.get("body", ""),
                url,
                candidate.get("source", ""),
                candidate.get("published", ""),
                digest,
                score,
                utc_now(),
            ),
        )
        if cursor.rowcount:
            return {"id": cursor.lastrowid, "title": title, "summary": summary,
                    "url": url, "source": candidate.get("source", ""), "score": score,
                    "dimensions": dimensions}
    except sqlite3.IntegrityError:
        return None
    return None


def collect_rss_module(path, module, sources):
    initialize_database(path)
    connection = connect_database(path)
    candidates = []
    issues = []
    started = utc_now()
    successful = 0
    try:
        for source, url in sources:
            try:
                entries = fetch_rss(source, url)
                successful += 1
                for entry in entries:
                    candidate = store_candidate(connection, module, entry)
                    if candidate:
                        candidates.append(candidate)
                connection.commit()
            except (RuntimeError, sqlite3.Error) as error:
                issues.append(f"{source}: {error}")
        connection.execute(
            """
            INSERT INTO intelligence_runs
            (module, success, candidates, published, error, started_at, completed_at)
            VALUES (?, ?, 0, 0, ?, ?, ?)
            """,
            (module, 1 if successful else 0, "; ".join(issues) if issues else None,
             started, utc_now()),
        )
        connection.commit()
    finally:
        connection.close()
    return {"candidates": candidates, "sources_checked": successful, "issues": issues}


def select_one(connection, module):
    row = connection.execute(
        """
        SELECT id, title, summary, body, source_url, source_name, quality_score
        FROM intelligence_content
        WHERE module = ? AND status = 'candidate' AND quality_score >= ?
        ORDER BY quality_score DESC, published_at DESC, created_at DESC
        LIMIT 1
        """,
        (module, QUALITY_THRESHOLD),
    ).fetchone()
    return row


def format_post(module, row):
    labels = {
        "ai_news": "AI NEWS & INDUSTRY INTELLIGENCE",
        "research_paper": "RESEARCH PAPER INTELLIGENCE",
        "ai_tools": "AI TOOLS & GITHUB DISCOVERY",
        "concept": "AI CONCEPT OF THE DAY",
        "challenge": "AI ENGINEERING CHALLENGE",
        "industry": "AI IN THE REAL WORLD",
        "safety": "AI SAFETY & ENGINEERING",
        "technology_radar": "AI TECHNOLOGY RADAR",
        "startup_radar": "AI STARTUP & PRODUCT RADAR",
        "weekly_report": "WEEKLY AI INTELLIGENCE REPORT",
    }
    title = row[1]
    summary = row[2] or "Primary-source summary not available."
    source = row[5] or "Source not specified"
    url = row[4] or ""
    body = row[3] or ""
    lines = [f"🧠 {labels.get(module, module.upper())}", "", title]
    if body:
        lines.extend(["", body])
    else:
        lines.extend(["", summary])
    lines.extend(["", f"Source: {source}", f"Quality score: {row[6]}/100"])
    if url:
        lines.append(f"🔗 {url}")
    return "\n".join(lines)[:3900]


def publish_one(path, module):
    initialize_database(path)
    connection = connect_database(path)
    try:
        row = select_one(connection, module)
        if not row:
            return {"published": False, "reason": "No candidate met the quality threshold"}
        message = format_post(module, row)
        send_telegram_message(message)
        connection.execute(
            "UPDATE intelligence_content SET status = 'published', published_at_utc = ? WHERE id = ?",
            (utc_now(), row[0]),
        )
        connection.execute(
            "UPDATE intelligence_runs SET published = published + 1 "
            "WHERE id = (SELECT MAX(id) FROM intelligence_runs WHERE module = ?)",
            (module,),
        )
        connection.commit()
        return {"published": True, "id": row[0], "title": row[1]}
    finally:
        connection.close()


def record_learning(path, module, topic_key, title, difficulty):
    initialize_database(path)
    connection = connect_database(path)
    try:
        connection.execute(
            """
            INSERT OR IGNORE INTO learning_history
            (topic_key, module, title, difficulty, covered_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (topic_key, module, title, difficulty, utc_now()),
        )
        connection.commit()
    finally:
        connection.close()


def publish_concept(path):
    initialize_database(path)
    connection = connect_database(path)
    try:
        covered = {row[0] for row in connection.execute(
            "SELECT topic_key FROM learning_history WHERE module = 'concept'"
        )}
        choice = next((item for item in CONCEPTS if item[0] not in covered), None)
        if not choice:
            choice = CONCEPTS[0]
        key, title, summary = choice
        digest = content_hash("concept", title)
        score, _ = score_candidate(title, summary, "Curated curriculum", "concept")
        connection.execute(
            """
            INSERT OR IGNORE INTO intelligence_content
            (module, title, summary, body, content_hash, quality_score, status, created_at)
            VALUES ('concept', ?, ?, ?, ?, ?, 'candidate', ?)
            """,
            (title, summary, (
                "Simple explanation\n"
                f"{summary}\n\n"
                "Why it exists\nUse it to understand model behavior and engineering tradeoffs.\n\n"
                "How it works\nStudy the data flow, state, and objective function for this concept.\n\n"
                "Practical example\nImplement a small end-to-end example with observable metrics.\n\n"
                "Interview question\nExplain the concept, where it fails, and how you would evaluate it."
            ), digest, max(score, QUALITY_THRESHOLD), utc_now()),
        )
        connection.commit()
    finally:
        connection.close()
    result = publish_one(path, "concept")
    if result["published"]:
        record_learning(path, "concept", key, title, 2)
    return result


def publish_challenge(path):
    initialize_database(path)
    connection = connect_database(path)
    try:
        choice = CHALLENGES[datetime.now(INDIA_TIMEZONE).toordinal() % len(CHALLENGES)]
        key, title, summary = choice
        digest = content_hash("challenge", title)
        score, _ = score_candidate(title, summary, "Original curriculum", "challenge")
        body = (
            f"Problem\n{summary}\n\n"
            "Expected input/output\nDefine a JSON input contract and deterministic output schema.\n\n"
            "Dataset\nUse a small private sample dataset; do not use production or sensitive data.\n\n"
            "Technical requirements\nProvide tests, logging, retries, and measurable quality criteria.\n\n"
            "Hints\nStart with a baseline, add instrumentation, then improve only with evidence.\n\n"
            "Evaluation criteria\nCorrectness, quality, cost, latency, security, and failure handling.\n\n"
            "Advanced extension\nAdd an offline benchmark and report confidence intervals."
        )
        connection.execute(
            """
            INSERT OR IGNORE INTO intelligence_content
            (module, title, summary, body, content_hash, quality_score, status, created_at)
            VALUES ('challenge', ?, ?, ?, ?, ?, 'candidate', ?)
            """,
            (title, summary, body, digest, max(score, QUALITY_THRESHOLD), utc_now()),
        )
        connection.commit()
    finally:
        connection.close()
    result = publish_one(path, "challenge")
    if result["published"]:
        record_learning(path, "challenge", key, title, 3)
    return result


def run_daily_intelligence(path=DB_PATH):
    news = collect_rss_module(path, "ai_news", AI_NEWS_SOURCES)
    papers = collect_rss_module(path, "research_paper", PAPER_SOURCES)
    tools = collect_rss_module(path, "ai_tools", AI_TOOL_SOURCES)
    model_updates = collect_rss_module(path, "model_update", MODEL_SOURCES)
    concept = publish_concept(path)
    challenge = publish_challenge(path)
    published = [publish_one(path, "ai_news"), publish_one(path, "research_paper")]
    published.append(publish_one(path, "ai_tools"))
    if model_updates["candidates"]:
        published.append(publish_one(path, "model_update"))
    return {
        "news": news,
        "papers": papers,
        "tools": tools,
        "model_updates": model_updates,
        "concept": concept,
        "challenge": challenge,
        "published": published,
        "issues": (
            news["issues"]
            + papers["issues"]
            + tools["issues"]
            + model_updates["issues"]
        ),
    }


def run_weekly_intelligence(path=DB_PATH):
    today = datetime.now(INDIA_TIMEZONE)
    if today.weekday() != 6:
        return {"published": False, "reason": "Weekly report is scheduled for Sunday"}
    industry = collect_rss_module(path, "industry", INDUSTRY_SOURCES)
    safety = collect_rss_module(path, "safety", SAFETY_SOURCES)
    radar = collect_rss_module(path, "technology_radar", TECHNOLOGY_RADAR_SOURCES)
    startups = collect_rss_module(path, "startup_radar", STARTUP_RADAR_SOURCES)
    published_modules = [
        publish_one(path, "industry"),
        publish_one(path, "safety"),
        publish_one(path, "technology_radar"),
        publish_one(path, "startup_radar"),
    ]
    initialize_database(path)
    connection = connect_database(path)
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
        rows = connection.execute(
            """
            SELECT module, title, summary, source_name, source_url
            FROM intelligence_content
            WHERE status = 'published' AND published_at_utc >= ?
            ORDER BY quality_score DESC
            LIMIT 25
            """,
            (cutoff,),
        ).fetchall()
    finally:
        connection.close()
    if not rows:
        return {
            "published": False,
            "reason": "No published developments to synthesize",
            "module_deliveries": published_modules,
        }
    body = "\n".join(
        f"{index}. [{module}] {title} — {summary or 'See source.'}"
        for index, (module, title, summary, _source, _url) in enumerate(rows[:10], 1)
    )
    result = publish_weekly_snapshot(path, body)
    result["module_deliveries"] = published_modules
    return result


def publish_weekly_snapshot(path, body):
    initialize_database(path)
    connection = connect_database(path)
    try:
        title = f"Weekly AI Intelligence Report — {datetime.now(INDIA_TIMEZONE).date().isoformat()}"
        digest = content_hash("weekly_report", title)
        connection.execute(
            """
            INSERT OR IGNORE INTO intelligence_content
            (module, title, summary, body, content_hash, quality_score, status, created_at)
            VALUES ('weekly_report', ?, ?, ?, ?, 100, 'candidate', ?)
            """,
            (title, "Synthesized developments from the last seven days.", body, digest, utc_now()),
        )
        connection.commit()
    finally:
        connection.close()
    return publish_one(path, "weekly_report")
