# krx-news-client Guide

New here? Start with the [README](../README.en.md).

<!-- toc -->
- [Detailed Usage](#detailed-usage)
- [Design Rationale](#design-rationale)
- [Toss Caveats](#toss-caveats)
- [Response Fields](#response-fields)
- [Architecture](#architecture)
<!-- /toc -->

## Detailed Usage

### Synchronous Functions and DataFrames

Functions you call once without `await`. They run in scripts and in Jupyter (where an event loop is already running, they use a fresh loop in a worker thread).

```python
from krx_news_client import find_company, get_disclosures, get_news, read_disclosure, search_news, to_dataframe

get_news(["market", "industry"], tickers=["005930"], limit=10)   # Yonhap, no key
get_disclosures(["삼성전자", "000660"], keyword="자기주식", days=365)  # DART_API_KEY
read_disclosure("20261029800391", max_chars=4000)                 # filing text
search_news("삼성전자", tickers=["005930"], limit=50)              # NAVER_CLIENT_ID and SECRET
find_company("현대자동차")                                         # Company(corp_code, name, stock_code, ...)

df = to_dataframe(get_disclosures(["삼성전자"], days=365))          # pip install 'krx-news-client[pandas]'
df.to_csv("samsung.csv", encoding="utf-8-sig")                     # BOM so Excel reads Korean correctly
```

Each call opens a fresh connection; use the async classes below for polling loops or backfills. Time columns from `to_dataframe` keep the KST time zone; making them naive shifts them by nine hours in a database.

### Looking Up Companies by Name

`get_disclosures`, the CLI's `-t` and the MCP `ticker` argument take a DART company name wherever a stock code goes. Names are resolved with DART's company list (`corpCode.xml`, a 3.6 MB zip, about 4,000 listed companies).

- **Names are DART's formal Korean names.** Spaces and Latin case are ignored. "현대차" does not exist; "현대자동차" does. An unknown name raises `ValueError` with close names (`Did you mean: 현대차증권 (001500), 현대자동차 (005380)?`).
- **When two companies share a name, the current one wins.** This happens when an old entity and the post-merger one share a name (삼성물산 000830 and 028260). The most recently modified one in DART is chosen; if the dates tie, it raises instead of guessing.
- **Stock codes start with a digit** (including new codes such as `0068Y0`), so six-letter Latin names such as `SIMPAC` are not mistaken for codes. ETF and ETN codes are reported as not filing on DART.
- **The list stays in process memory for a day** and is never written to disk. The first download takes about a second.
- **Up to 10 tickers are searched per company.** Calling `list.json` with `corp_code` usually takes one call per company and has no 3-month window, so `days` goes up to 3660 (about ten years). With no tickers or more than 10, the whole market is scanned and filtered, capped at 7 days.

```python
from krx_news_client import CompanyDirectory, DartScraper
from krx_news_client.companies import load_companies

async with DartScraper.from_env() as dart:
    companies = await load_companies(dart)          # CompanyDirectory, cached for a day
    samsung = companies.resolve("삼성전자")          # Company(corp_code="00126380", stock_code="005930", ...)
    rows = await dart.scrape_disclosures(bgn_de="20160101", end_de="20261231", corp_code=samsung.corp_code)
```

### Yonhap RSS

No key needed. Returns the current snapshot of the section feeds (`market` for Market+, `economy`, `industry`, `news` for everything), newest first. RSS carries no article body, so `content` is empty and `summary` holds the opening. `tickers` comes from `Company[005930]` mentions in the title or summary; articles without one have none (on 2026-12-06, 16 of 401 articles across the four feeds had one).

```python
async with YonhapScraper() as yna:
    articles = await yna.scrape_news(["market", "industry"])   # returns the rest if one feed fails
    strict = await yna.scrape_news(["market"], strict=True)     # raises on the first failure
```

Per the [RSS notice](https://www.yna.co.kr/rss/index), the feeds are for personal, non-commercial use, and they carry "no AI training or use". That is why the MCP server leaves them out.

### Naver Search API

`NaverNewsScraper.from_env()` reads `NAVER_CLIENT_ID` and `NAVER_CLIENT_SECRET` (missing keys raise `NaverKeyMissingError` with signup steps). Search companies by name; six-digit codes match almost nothing.

```python
from datetime import date

async with NaverNewsScraper.from_env() as naver:
    news = await naver.search_news("삼성전자", tickers=["005930"], since=date(2026, 11, 20), limit=300)
```

- `limit` is 1 to 1,099 (`start` stops at 1,000). With `since`, paging stops once a whole page is older.
- `tickers` are attached to the results as given. A search hit is not guaranteed to be about that stock, so they are never added automatically.
- Out-of-range arguments raise `ValueError` before any request; API errors raise `NaverAPIError` (with signup steps on 401/403).
- The [terms](https://developers.naver.com/products/terms/) forbid storing or caching results (except up to 21 days of server history), feeding them to AI, and giving them to third parties. That is why the CLI's `search` has no `--csv`.

### DART: Polling & Backfilling

```python
from krx_news_client import DartScraper

async with DartScraper(api_key="...") as scraper:   # or DartScraper.from_env()
    disclosures = await scraper.scrape_disclosures()  # Default: yesterday–today (KST), all markets

scraper = DartScraper(api_key=["key1", "key2", "key3"])  # Auto-rotates to next key on quota exceeded
disclosures = await scraper.scrape_disclosures(
    bgn_de="20250101", end_de="20250331", corp_cls="Y"  # Y=KOSPI, K=KOSDAQ, N=KONEX
)
```

For one company, pass `corp_code=` (see [Looking Up Companies by Name](#looking-up-companies-by-name)) to get only its filings with no date window. For raw DART responses, use `search_disclosures` (one page), `search_disclosures_all` (all pages), or `search_disclosures_range` (multi-year, multi-market). DART restricts searches without a specific company to **3 calendar months**, which `search_disclosures_range` splits automatically via `quarter_ranges`:

```python
rows = await scraper.search_disclosures_range(bgn_de="20160901", end_de="20260915", corp_cls=["Y", "K"])
docs = await scraper.fetch_document(rows[0]["rcept_no"])  # Disclosure text (document.xml) -> docs[0].text
```

API keys never appear in logs — instantiating `DartScraper` masks `crtfc_key=…` with `***` in `httpx` loggers and raised exception messages (log levels unchanged). Code that logs request URLs directly can call `mask_secrets()`.

### Polling

```python
from krx_news_client import Deduplicator

dedup = Deduplicator()
while True:
    for article in dedup.filter_new(await yna.scrape_news()):
        handle(article)
    await asyncio.sleep(180)
```

The same scraper instance can be called across multiple `asyncio.run` invocations (it recreates the HTTP client when the event loop changes). More examples are in [`examples/`](../examples/).

### Toss: Article Bodies & Per-Ticker History

> Since about 2026-10-30 (first confirmed 2026-11-26, rechecked 12-06) Toss blocks session-less requests, so the calls below raise `TossBlockedError`. Get news from `YonhapScraper` or `NaverNewsScraper` (see the README).

```python
from datetime import date

async with TossScraper() as scraper:
    detail = await scraper.fetch_article_detail(articles[0].url)  # Full body, sentiment label, original URL
    raw = await scraper.fetch_article_detail_raw(articles[0].url)  # Same as raw dict (preserves body block structure)
    history = await scraper.scrape_company_news(                  # Per-ticker news, paginated backward
        "005930", since=date(2025, 6, 1), max_pages=20     # date = 00:00 KST of that day
    )
    items, _ = await scraper.company_news_page("005930", number=1)  # One page as raw dict
```

## Design Rationale

- **A library, not a server.** No scheduler, cache, or storage layer. It queries sources on demand inside the caller's process and returns normalized records; persistence belongs to the caller ([quant-airflow](https://github.com/younghwan91/quant-airflow) uses this library to ingest into TimescaleDB). Same philosophy as [kiwoom-client](https://github.com/younghwan91/kiwoom-client).
- **Exceptions beat silent zeros.** Because outputs feed backtests and live trading, an empty list mistaken for "no news that day" leaves silent holes in the data. Schema changes in per-ticker news raise `TossResponseError` (the dashboard feed defaults to `strict=False` to skip failed feeds, or raises with `strict=True`), bad arguments raise `ValueError`, and DART quota exhaustion raises `DartQuotaExceededError` to distinguish "no disclosures" (`status=013`) from "quota exceeded" (`status=020`).
- **Strict and tolerant paths stay separate.** `search_disclosures*` propagates `DartAPIError` (for backfills), whereas `scrape_disclosures` logs error pages and returns everything collected so far (for live polling).
- **News and disclosures only.** Toss supply/demand, order books, AI signals, and real-time rankings are excluded. Official APIs exist for order flow/books, and signals/rankings cannot be reproduced historically.
- **All timestamps are tz-aware KST.** Korean tickers are normalized to 6 digits.

## Toss Caveats

Because Toss is an **unofficial internal API**, it may break or block requests without notice. Pitfalls verified on the per-ticker news endpoint (`/api/v2/news/companies/{code}`) as of 2026-09-15 and 2026-10-05:

- **6-digit codes only.** Passing `A005930` or an ISIN returns 0 items with no error. The library strips a leading `A` and raises `ValueError` for any other format.
- **1-indexed pages.** `number=0` returns HTTP 400 from Toss, so `ValueError` is raised before the request.
- **Max page size is 100.** `size=101` or higher returns an empty page with no error, so `ValueError` is raised.
- **10,000-item offset limit.** When `number × size` exceeds 10,000, Toss returns HTTP 400 (`pagination-limit`). Because it is offset-based rather than page-count-based, shrinking `size` does not reach further back. `scrape_company_news` logs a warning and stops just before the limit; `company_news_page` raises `ValueError` before requesting. For large-cap stocks, 10,000 items is less than 6 months.
- **`lastPage` is unreliable.** Even when a page is just a few items short of `size`, `lastPage` can return `True` while more pages remain. `scrape_company_news` therefore paginates until an empty page is returned.
- **Ordering is approximate.** Items within a page are not strictly sorted, and adjacent pages overlap by roughly a day. `since` therefore stops only when an entire page is older than `since`, and results are deduplicated by `id` and sorted newest-first.
- **Market-wide articles are mixed in.** Articles such as "KOSPI close" have no `stockCodes`, so `tickers` is empty.

Request throttling defaults to 0.5–1.5s random jitter for Toss (`BaseScraper` defaults to 0.5–2.0s) to stay conservative against rate-limiting on an unofficial API. Adjust `scraper.min_delay` and `scraper.max_delay` if higher throughput is needed. DART is an official API constrained only by daily quota, so its delay is 0.

## Response Fields

`NewsArticle`

| Field | Description |
|---|---|
| `id` | Unique ID (`{source}:{12-char md5 of url}`) |
| `source` | Source (`dart` / `yonhap` / `naver` / `toss`) |
| `category` | `disclosure` / `market` / `stock` / `economy` / `analysis` / `breaking` |
| `title` | Headline |
| `url` | Article URL |
| `content` | Body text (populated by `fetch_article_detail` and `scrape_company_news`) |
| `summary` | Summary |
| `tickers` | Related tickers: 6-digit codes for KR stocks (e.g. `005930`), Toss raw codes for overseas stocks |
| `author` | Author / publisher |
| `published_at` | Publication timestamp (tz-aware KST) |
| `collected_at` | Collection timestamp |
| `news_id` | Toss article ID |
| `nation` | Target market (`KR` / `US`) |
| `sentiment` | Toss sentiment label (on detail fetch) |
| `original_url` | Original publisher URL (on detail fetch) |

`Disclosure` shares `id`, `source`, `title`, `url`, `published_at`, and `collected_at`, omits `category`, `content`, `summary`, `tickers`, and `author`, and adds:

| Field | Description |
|---|---|
| `company` · `ticker` | Company name · Ticker (empty string if unlisted) |
| `disclosure_type` | Raw disclosure title (`report_nm`) |
| `rcept_no` | Receipt number — ordering within the same day, deduplication key |
| `corp_code` · `corp_cls` | DART corp code · Market class (`Y` / `K` / `N` / `E`) |
| `rm` | DART remarks |
| `is_correction` | Whether it is a correction filing starting with `[기재정정]`, `[첨부정정]`, etc. |

`published_at` is 00:00 KST on the filing **date** — the DART list API does not include filing time.

## Architecture

```mermaid
flowchart LR
    Caller["Python code · krx-news CLI\n· MCP server"]

    subgraph Client["krx-news-client"]
        direction TB
        Easy["easy.py (sync)\nget_news · get_disclosures\nread_disclosure · search_news\nfind_company"]
        Queries["queries.py · companies.py\nname → stock code · corp_code\nper-company / whole-market search"]
        Yonhap["YonhapScraper"]
        Naver["NaverNewsScraper"]
        Dart["DartScraper"]
        Toss["TossScraper\n(blocked since about 2026-10-30)"]
        Base["BaseScraper\nthrottle · retries · 429 backoff"]
        Schema["schemas.py\nNewsArticle · Disclosure · Company"]
        Frame["frame.py\nto_dataframe"]

        Easy --> Queries --> Dart
        Easy --> Yonhap
        Easy --> Naver
        Yonhap --> Base
        Naver --> Base
        Dart --> Base
        Toss --> Base
        Base -.-> Schema
        Schema -.-> Frame
    end

    YnaAPI[("Yonhap RSS\n(no key)")]
    NaverAPI[("Naver Search API\n(free key)")]
    DartAPI[("DART Open API\nlist.json · document.xml\n· corpCode.xml")]
    TossAPI[("Toss Securities\n(unofficial internal API)")]

    Caller --> Client
    Base --> YnaAPI
    Base --> NaverAPI
    Base --> DartAPI
    Base --> TossAPI
```

`BaseScraper` handles shared transport concerns (retries on 429/5xx only, 429 backoff), while each scraper only parses source responses into normalized schemas.
