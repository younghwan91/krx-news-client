# Copilot Instructions — krx-news-client

## Build, Test, Lint

```bash
# Setup (venv)
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Run full test suite
pytest

# Run single test file or test
pytest tests/test_models.py -v
pytest tests/test_scrapers.py::TestBaseScraper::test_make_article -v

# Lint and types (CI runs these; the repo is not ruff-formatted, so do not run `ruff format`)
ruff check src/ tests/
pip install mypy && mypy
```

## Architecture

**Client library, not a server.** Each `*Scraper` calls its source directly (HTTP) when invoked and returns normalized `NewsArticle`/`Disclosure` objects — no background process, no cache, no scheduling. Callers (e.g. an Airflow collector) decide when to call and where to store results.

### Key layers

- `scrapers/base.py` — `BaseScraper`: shared httpx client, retry/backoff, throttling, user-agent rotation
- `scrapers/{dart,yonhap,naver,toss}.py` — one scraper per source (Toss has rejected session-less requests since about 2026-10-30)
- `models/schemas.py` — `NewsArticle`, `Disclosure`, `NewsCategory`, `NewsSource`
