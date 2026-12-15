# AI Intelligence Source Coverage

## Primary configured sources

| Module | Sources |
|---|---|
| AI news | OpenAI, Google DeepMind, Hugging Face, NVIDIA, Microsoft Research |
| Research papers | arXiv CS.AI and arXiv Machine Learning |
| AI tools | Hugging Face blog feed |
| Model updates | Hugging Face blog feed |
| Concepts | Curated, deduplicated learning curriculum |
| Engineering challenges | Curated, progressively reusable practice prompts |

## Selection rules

- Primary publisher sources are preferred.
- URLs and normalized content are deduplicated.
- Candidates receive a deterministic quality score before publication.
- The configurable minimum score is `INTELLIGENCE_QUALITY_THRESHOLD` (default 70).
- No post is forced when no candidate passes the threshold.
- Published content is stored in SQLite for deduplication and learning history.
- Benchmark claims and GitHub links must come from source content; the bot does not fabricate them.

## Scheduling

GitHub Actions invokes the daily intelligence engine three times per day and uses a Sunday run for weekly synthesis. The Telegram, API, and database remain separate components. `main.py` is the only scheduled orchestration entry point.

## Telegram configuration

- `BOT_TOKEN`
- `CHAT_ID`
- `TELEGRAM_WEBHOOK_SECRET`
- `DATABASE_PATH`
- Optional `LLM_API_URL`, `LLM_API_KEY`, and `LLM_MODEL`

## Job functionality

Job scraping, job APIs, job notifications, saved-job tracking, and application tracking are removed from the active orchestration. Legacy job modules may remain in the repository for historical tests but are not invoked by `main.py`, the workflow, or the intelligence API.
