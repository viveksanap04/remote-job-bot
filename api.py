import asyncio
import logging
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import requests
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from career_engine import (
    DB_PATH,
    connect_database,
    initialize_database,
)
from telegram_bot import dispatch_pending, process_telegram_update, verify_webhook_secret


DASHBOARD_PATH = Path(__file__).resolve().with_name("dashboard.html")
LOGGER = logging.getLogger(__name__)


async def outbox_worker():
    while True:
        try:
            await asyncio.to_thread(dispatch_pending)
        except Exception:
            LOGGER.exception("Telegram outbox worker failed")
        await asyncio.sleep(15)


@asynccontextmanager
async def lifespan(_app):
    initialize_database()
    worker = asyncio.create_task(outbox_worker())
    try:
        yield
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass


app = FastAPI(title="AI Intelligence & Research Bot", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def like_contains(value):
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def query(sql, parameters=()):
    connection = connect_database(DB_PATH)
    try:
        connection.row_factory = sqlite3.Row
        return [dict(row) for row in connection.execute(sql, parameters).fetchall()]
    finally:
        connection.close()


@app.get("/")
def dashboard():
    if not DASHBOARD_PATH.exists():
        raise HTTPException(status_code=404, detail="Dashboard file is missing")
    return FileResponse(DASHBOARD_PATH)


@app.get("/health")
def health():
    query("SELECT 1 AS ok")
    return {"status": "ok"}


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    secret_token: Optional[str] = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
):
    if not verify_webhook_secret(secret_token):
        raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret")
    try:
        update = await request.json()
    except ValueError as error:
        raise HTTPException(status_code=400, detail="Invalid JSON update") from error
    try:
        await run_in_threadpool(process_telegram_update, update)
    except (requests.RequestException, RuntimeError, ValueError, sqlite3.Error) as error:
        raise HTTPException(status_code=503, detail="Unable to process Telegram update") from error
    return {"ok": True}


@app.get("/summary")
def summary():
    def count(sql):
        return query(sql)[0]["count"]

    return {
        "intelligence": count("SELECT COUNT(*) AS count FROM intelligence_content"),
        "published": count("SELECT COUNT(*) AS count FROM intelligence_content WHERE status = 'published'"),
        "news": count("SELECT COUNT(*) AS count FROM intelligence_content WHERE module = 'ai_news'"),
        "learning_history": count("SELECT COUNT(*) AS count FROM learning_history"),
    }


@app.get("/news")
def news(limit: int = 50):
    return query(
        """
        SELECT * FROM intelligence_content
        WHERE status = 'published'
        ORDER BY COALESCE(published_at_utc, created_at) DESC, quality_score DESC
        LIMIT ?
        """,
        (min(max(limit, 1), 200),),
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
