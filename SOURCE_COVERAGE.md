# Source coverage and integration notes

Counts below are from endpoint checks on 2026-11-12. The four newly added employer endpoints were smoke-tested on 2026-12-01; only their HTTP availability was recorded, not live listing counts. These checks do not guarantee future availability or independently verify every listing.

## Global remote jobs

| Source | Integration | Endpoint check |
|---|---|---|
| We Work Remotely | Public RSS | Parsed 25 listings |
| Remote OK | Public JSON API | Parsed 98 listings |
| Himalayas | Public jobs API | Parsed 20 listings |
| Remotive | Public JSON API | Parsed 14 listings |
| Jobicy | Public jobs API | Parsed 100 listings |
| Arbeitnow | Public job-board API | Parsed 300 listings |
| OpenAI | Public Ashby job-board API | HTTP 200; compensation-enabled endpoint |
| Anthropic | Public Greenhouse job-board API | 670 listings returned |
| Databricks | Public Greenhouse job-board API | 909 listings returned |
| Scale AI | Public Greenhouse job-board API | 170 listings returned |
| GitLab | Public Greenhouse job-board API | HTTP 200 |
| Dropbox | Public Greenhouse job-board API | HTTP 200 |
| Spotify | Public Lever postings API | HTTP 200 |
| **Total** | **13 configured source endpoints** | **Four additional employer boards checked on 2026-12-01** |
| Working Nomads | Not integrated | The probed RSS URL returned HTTP 404; no replacement feed/API was verified |
| Remote.co | Not integrated | The public feed probe timed out; no stable public API/feed was verified |
| Jobspresso | Not integrated | Its public RSS feed returned no entries during the latest check |

Company sources use official public Greenhouse, Ashby, and Lever job-board APIs and link to the employers' own listings. New Ashby and Lever adapters retain structured workplace mode, employment type, compensation, and posting dates where the source provides them. Greenhouse feeds request pay-transparency fields and only use a salary range when its pay period is explicit. All listings pass through the same AI/ML and remote-status filters as other sources; location restrictions remain separate from work mode and are not assumed to be worldwide. Sources cover employers in multiple countries, but a global source does not imply that every remote opening accepts candidates worldwide. India-eligible alerts continue to require explicit eligibility evidence. Listings are not independently validated, and application links remain labeled unverified. Four new endpoints (OpenAI, GitLab, Dropbox, Spotify) returned HTTP 200 during a check on 2026-12-01; live record counts are not included in that smoke check.

The six career tracks are AI/ML Engineering, Data Science & Analytics, Generative AI & LLMs, NLP, Computer Vision, and Data Engineering & MLOps. Experience classification preserves Fresher, Internship, Trainee, Junior, Entry Level, Associate, 0–1 years, and 0–2 years as distinct target labels.

Classified career-track listings are retained even when India eligibility or work mode is unknown; unknown is not silently converted into eligibility. India eligibility and remote work mode are independent classifications. Worldwide/anywhere/global remote roles are eligible, but a US-based employer alone is not evidence of a US-only restriction. Explicit country restrictions and work-authorization requirements can make a job ineligible.

India eligibility is stored as `ELIGIBLE_INDIA`, `INELIGIBLE_INDIA`, or `UNKNOWN_ELIGIBILITY`. Existing lowercase values are upgraded during database initialization.

Telegram job alerts require a supported career track, fully remote work with no mandatory office attendance, explicit India eligibility, no explicit senior-level requirement, a valid HTTP(S) application URL, and a relevance score of at least 70/100. Unknown or ineligible jobs, hybrid/onsite roles, and lower-scoring jobs remain stored for dashboard filtering and review but are never sent as confirmed India-eligible alerts. The dashboard can filter by career track, seniority, work mode, and India eligibility. Application URLs and company details remain labeled unverified unless independently checked.

## India job sources

Cutshort, Naukri, Wellfound, and National Career Service are not integrated. During the endpoint check, Naukri returned HTTP 403; the other portals loaded their public pages, but no documented public job API/feed was verified. The bot queries official public ATS JSON APIs; it does not scrape company career-page HTML. No login, CAPTCHA, or access-control workaround is used.

These checks are endpoint smoke tests, not a review or approval of each portal's terms. `india_jobs.py` reports counts for India Remote, India Hybrid, and India Onsite records already collected by configured sources. An empty category is not evidence that no such jobs exist. Use of these portals for automated collection requires an official API/feed and review of its access terms.

Additional candidate sources—Wellfound, Y Combinator Work at a Startup, We Work Remotely, Remote OK, Himalayas, Remotive, LinkedIn Jobs, and Naukri—are not claimed as new integrations by this project update. Sources without a verified, permitted API or feed remain unintegrated; no login, access-control, or scraping workaround is used.

## AI/ML news and reports

The news engine covers official feeds/pages for OpenAI, Google DeepMind, Anthropic, Hugging Face, NVIDIA, Microsoft Research, Google Research, AWS Machine Learning, and arXiv AI/ML/vision/statistical-ML feeds. MIT Technology Review was removed so the configured list matches the requested first-party and research sources.

Items must match AI/ML topics before storage. URLs and similar article content are deduplicated. Important new items can trigger a Telegram update; the daily report ranks up to ten recent items and includes the publisher, source date when available, publisher-provided summary, topic, and article URL. Research-feed items are labeled as papers. A daily report is recorded once per Asia/Kolkata calendar date; empty reporting windows are stated as empty rather than filled with invented stories.

## Architecture and scheduling

`main.py` is the orchestration entry point. It runs the job engine and then the news engine independently, so a failed engine does not prevent the other from running. The GitHub Actions workflow runs hourly and at 00:00 Asia/Kolkata (18:30 UTC) for the daily news report. Manual workflow dispatch also requests the daily report, with database deduplication preventing another post on the same local date.

The workflow uses the existing `BOT_TOKEN` and `CHAT_ID` secrets. For local runs, set them in `.env`, which is excluded by `.gitignore`, then run `python main.py`; use `python main.py --daily-report` to request the once-per-day report.

## Telegram chatbot

The Telegram integration supports both FastAPI webhooks and a persistent long-polling worker. Use exactly one mode for a bot token at a time; Telegram does not allow `getUpdates` while a webhook is active.

The bot supports `/search`, `/prefs`, `/saved`, `/track`, `/unsubscribe`, and `/help`, plus natural-language search. Inline job actions save, track, or dismiss a listing; an Apply button opens the stored listing/application URL. Preferences and saved jobs are scoped to Telegram user IDs. Incoming update IDs are deduplicated and outbound messages are stored in a retryable SQLite outbox.

Required settings:

- `BOT_TOKEN` — Telegram bot token.
- `DATABASE_PATH` — optional path to the persistent SQLite database; keep it on durable storage shared by the API, job collector, and bot worker.
- `TELEGRAM_WEBHOOK_SECRET` — required for webhook mode.

For polling mode, run `python telegram_polling.py` as a persistent process. Run `python telegram_polling.py --clear-webhook` when switching from webhook mode. For webhook mode, serve FastAPI behind a public HTTPS reverse proxy (for example `uvicorn api:app --host 0.0.0.0 --port 8000`) and configure the bot with `python telegram_polling.py --set-webhook https://your-host/telegram/webhook`. Run `python telegram_polling.py --set-commands` once to add the command menu to Telegram.

Optional natural-language interpretation is disabled by default. To enable it, configure `LLM_API_URL` (an OpenAI-compatible chat-completions endpoint), `LLM_API_KEY`, and `LLM_MODEL`; each user must also explicitly opt in with `/prefs llm on`. Only that user's search text is sent to the configured provider, and only when deterministic parsing did not identify search filters.

The SQLite database now includes Telegram user IDs, preferences, saved-job state, update IDs, and pending notification text. The GitHub Actions workflow drops private chatbot and application tables before running its scheduled collector; its committed database is not a shared production database for the bot. Treat any live chatbot database as private user data: do not publish or commit it, and configure a durable private `DATABASE_PATH` before deployment. SQLite is intended for a single-host prototype, not multiple concurrently writing replicas.
