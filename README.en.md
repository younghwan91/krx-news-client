<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/brand/wordmark-dark.svg">
  <img alt="krx-news-client" src="docs/images/brand/wordmark-light.svg" height="52">
</picture>

# krx-news-client

**A Python client for DART disclosures and Korean stock news (Yonhap RSS, Naver Search API) in one unified schema.**

Find filings by company name and read the filing text, plus a keyless news feed and per-company news search: from three lines of plain Python, from your terminal with one `uvx krx-news-client`, or from an AI agent through the [MCP server](#ai-agents-mcp).

[![CI](https://github.com/younghwan91/krx-news-client/actions/workflows/ci.yml/badge.svg)](https://github.com/younghwan91/krx-news-client/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/github/license/younghwan91/krx-news-client)](LICENSE)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-younghwan--chae-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/younghwan-chae/)

[Docs](docs/guide.en.md) · [Examples](examples/) · [한국어](README.md) · [Issues](https://github.com/younghwan91/krx-news-client/issues)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.png">
  <img alt="A 90-day timeline of DART filings for five companies looked up by name, colored by filing kind, with cards showing one filing's record and items read from its text" src="docs/images/hero-light.png" width="100%">
</picture>

<p align="center"><sub>Ninety days of filings fetched by company name, and the dividend total and record date read from one filing's text. A live DART run on 2026-12-06 (<code>scripts/make_hero.py</code>).</sub></p>

## Quick Start

```bash
pip install krx-news-client   # Python 3.11+
```

```python
from krx_news_client import get_news

for a in get_news(limit=3):   # no key (Yonhap Market+ RSS)
    print(f"{a.published_at:%m-%d %H:%M}", a.tickers, a.title)
```

Runs as-is in a script or in Jupyter. It prints the latest Yonhap Market+ articles, newest first; a `Company[code]` mention in the article lands in `tickers`. Actual output from 2026-11-26:

```text
11-26 19:49 ['101000'] KS인더스트리, 50억원 유상증자…프라임라이트투자조합1호에 제3자배정
11-26 18:54 [] 자본시장개혁기구 수장에 메리츠 김용범…민간에 전권 부여(종합)
11-26 18:35 [] 무디스 "AI확산에 동일 산업 내 기업 간 신용도 격차 확대될 것"
```

| Function | Returns | Key |
|---|---|---|
| `get_news(tickers=["005930"])` | Latest Yonhap section articles | none |
| `get_disclosures(["삼성전자"], keyword="자기주식", days=365)` | DART filings by stock code or DART company name; up to 10 years with tickers, 7 days for the whole market. Corrections left out by default | `DART_API_KEY` (free at [opendart.fss.or.kr](https://opendart.fss.or.kr/)) |
| `read_disclosure("20261126000830")` | Filing text for a receipt number | `DART_API_KEY` |
| `search_news("삼성전자", tickers=["005930"])` | Naver news search results | `NAVER_CLIENT_ID` and `NAVER_CLIENT_SECRET` (free from the [Naver Developers console](https://developers.naver.com/apps/#/register) with the "Search" API enabled) |
| `find_company("현대자동차")` | A listed company's stock code and DART corp code | `DART_API_KEY` |

Company names are DART's formal Korean names. A short form such as "현대차" raises `ValueError` listing candidates such as `현대자동차 (005380)`.

With pandas, turn any result into a DataFrame (`pip install 'krx-news-client[pandas]'`). Time columns keep the KST time zone.

```python
from krx_news_client import get_disclosures, to_dataframe

df = to_dataframe(get_disclosures(["삼성전자"], days=365))   # a year of Samsung Electronics filings
```

Each call opens a fresh connection. For polling loops or backfills, use the async classes (`DartScraper`, `YonhapScraper`, `NaverNewsScraper`) instead; see the [examples gallery](#examples-gallery).

## In Your Terminal

One line, nothing to install. With no key at all you get the latest Yonhap Market+ articles.

<img alt="Real terminal output of krx-news watch and krx-news dart: Yonhap articles and DART filings for a watched stock, and a list of buyback filings" src="docs/images/cli-demo.png" width="100%">

```bash
uvx krx-news-client                         # latest Yonhap Market+ articles (no key)
uvx krx-news-client watch -t 005930 000660  # one line per new article or filing for your watch list
```

After `pip install krx-news-client` (0.6.0 or later) the same command is `krx-news`.

| Command | What it does | Key |
|---|---|---|
| `krx-news` (`news`) | Latest Yonhap section articles. `-t 005930` for one stock, `--json` for JSON. Company names such as `-t 삼성전자` need `DART_API_KEY` | none |
| `krx-news watch` | Prints only unseen articles (every 60 s) and filings (every 5 min). `--json` prints one JSON object per line (JSON Lines) to pipe into `jq` or a bot. `Ctrl+C` to stop | filings need `DART_API_KEY` |
| `krx-news dart -k 자기주식` | Recent filings by stock, title keyword or market. Correction filings are left out by default | `DART_API_KEY` |
| `krx-news dart -t 현대자동차 -d 365` | One company's filings for a year; up to 10 years with tickers | `DART_API_KEY` |
| `krx-news dart -t 삼성전자 --since 2026-01-01` | From that date to today (KST), so you don't have to count days. Can't be combined with `-d`; the same range limits apply | `DART_API_KEY` |
| `krx-news dart -t 삼성전자 -d 365 --csv 삼성전자.csv` | Saves the result as a CSV that opens in Excel as is (`news` too). Cells starting with `=`, `-` and the like get a leading `'` so Excel does not run them as formulas | `DART_API_KEY` |
| `krx-news doc 20261126000830` | The filing document for a receipt number, as plain text | `DART_API_KEY` |
| `krx-news search 삼성전자` | Naver news search, with source links | `NAVER_CLIENT_ID`, `_SECRET` |
| `krx-news doctor` | Checks keys, network and optional installs; for a missing key it shows where to get it and the command for your OS (PowerShell on Windows). Never prints key values | none |

## AI Agents (MCP)

<!-- mcp-name: io.github.younghwan91/krx-news-client (MCP registry PyPI ownership check, see server.json) -->

An MCP server lets agents such as Claude or Cursor find DART filings and **read the filing text itself**, not just the list API, so the agent can check what was actually decided.

```bash
claude mcp add krx-news -e DART_API_KEY=your-key -- uvx --from 'krx-news-client[mcp]' krx-news-client-mcp
```

<!-- mcp-configs:start -->
<details>
<summary>Claude Desktop, Cursor and VS Code setup</summary>

All three need [uv](https://docs.astral.sh/uv/getting-started/installation/) installed (`uvx` fetches and runs the package). If Claude Desktop on macOS cannot find `uvx`, put the full path from `which uvx` in `"command"`.

**Claude Desktop**: open `claude_desktop_config.json` via Settings → Developer → Edit Config (macOS `~/Library/Application Support/Claude/`, Windows `%APPDATA%\Claude\`). Save, then quit and reopen the app.

```json
{
  "mcpServers": {
    "krx-news": {
      "command": "uvx",
      "args": ["--from", "krx-news-client[mcp]", "krx-news-client-mcp"],
      "env": { "DART_API_KEY": "your-key" }
    }
  }
}
```

**Cursor**: put it in `~/.cursor/mcp.json` (all projects) or the project's `.cursor/mcp.json`.

```json
{
  "mcpServers": {
    "krx-news": {
      "command": "uvx",
      "args": ["--from", "krx-news-client[mcp]", "krx-news-client-mcp"],
      "env": { "DART_API_KEY": "your-key" }
    }
  }
}
```

**VS Code**: put it in the project's `.vscode/mcp.json`. VS Code asks for the key on first start and stores it, so it never sits in the file.

```json
{
  "inputs": [
    { "type": "promptString", "id": "dart-key", "description": "DART API key (opendart.fss.or.kr)", "password": true }
  ],
  "servers": {
    "krx-news": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "krx-news-client[mcp]", "krx-news-client-mcp"],
      "env": { "DART_API_KEY": "${input:dart-key}" }
    }
  }
}
```

</details>
<!-- mcp-configs:end -->

| Tool | What it does |
|---|---|
| `recent_disclosures` | Filings by stock code or company name, title keyword (`유상증자`, `자기주식`, `공급계약`) or market; up to 10 years with a ticker, 7 days for the whole market |
| `read_disclosure` | The filing text for a receipt number (up to `max_chars`) |
| prompt `disclosure_briefing` | Reads one company's recent major filings and sums up each in three lines |

Ask things like "read this week's filings for 에코프로 and tell me what was decided". There are deliberately no news tools: Yonhap RSS forbids AI use and the Naver Search API terms forbid feeding results to AI ([News Sources and Terms of Use](#news-sources-and-terms-of-use)). Every tool is read-only.

## What It Does

| Source | Data | Collection Method | Key |
|---|---|---|---|
| DART (dart.fss.or.kr) | Disclosure list & full text | Official Open API | Required (free) |
| Yonhap News (yna.co.kr) | Latest articles per section (Market+, economy, industry, all) | Public RSS | None |
| Naver Search API (openapi.naver.com) | News search by keyword or company name | Official Open API | Required (free) |
| Toss Securities (tossinvest.com) | Dashboard & per-ticker news, article body | Unofficial internal API | **Blocked since about 2026-10-30** |

- **Several sources, one schema.** `Disclosure` and `NewsArticle` share `id`, `source`, `title`, `url`, and `published_at` (tz-aware KST).
- **Exceptions instead of silent zeros.** A Toss block raises `TossBlockedError`, a missing key raises `NaverKeyMissingError` or `ValueError` with how to get one, bad paging arguments raise `ValueError` before requesting, and DART daily quota exhaustion raises `DartQuotaExceededError`.
- **Per-company news search.** `NaverNewsScraper.search_news("삼성전자", tickers=["005930"])` pages newest-first, up to 1,099 items.
- **Separate DART polling and backfill paths.** `scrape_disclosures()` handles multi-key auto-rotation and tolerant polling, while `search_disclosures*()` and `fetch_document()` provide strict backfilling.
- **Built-in deduplication.** `Deduplicator` yields only unseen items by `id` for articles and `rcept_no` for disclosures.

See the [Guide](docs/guide.en.md#detailed-usage) and [`examples/`](examples/) for full code examples. For how this differs from calling OpenDART directly, Naver, pykrx and FinanceDataReader, see [Compared with other approaches](docs/comparison.en.md).

## News Sources and Terms of Use

News is other people's content, and each source allows a different scope. The library only makes the requests; keeping to these terms is up to the caller (checked on each official page on 2026-11-26).

- **Yonhap RSS**: `robots.txt` allows `/rss/`. Per the [RSS page](https://www.yna.co.kr/rss/index) the feeds are for **non-commercial blogs and personal use only**, and each feed carries "no unauthorized reproduction or redistribution, no AI training or use". Commercial use needs a separate agreement with Yonhap.
- **Naver Search API**: the [terms](https://developers.naver.com/products/terms/) require showing that results are Naver search results with the original source and link, forbid **storing or caching results** (except up to 21 days on a server for history), and forbid **feeding the data to AI or giving it to third parties**. It does not suit long-term storage or backtest datasets.
- **DART** is the Financial Supervisory Service's official Open API, suited to storing and analysing filings. For LLM input or backtest storage, use DART filings.
- Naver Finance pages (`finance.naver.com`) are `Disallow: /` in robots, so this library does not scrape them. Google News RSS (`news.google.com/rss`) is also disallowed by robots and is not included.

## Examples Gallery

The snippets below run inside `async with DartScraper.from_env() as dart, YonhapScraper() as yna, NaverNewsScraper.from_env() as naver:` (with `from datetime import date` and `from krx_news_client import DartScraper, Deduplicator, NaverNewsScraper, YonhapScraper`). Every snippet is executed against mocked responses by [`tests/test_readme_gallery.py`](tests/test_readme_gallery.py).

<!-- gallery:start -->
**Disclosure alert for a watchlist** — one turn of a polling loop. Only new filings, corrections skipped.

```python
watch, seen = {"005930", "000660"}, Deduplicator()
for d in seen.filter_new(await dart.scrape_disclosures()):
    if d.ticker in watch and not d.is_correction: print(d.company, d.title, d.url)
```

**Breaking news for a watchlist** — pick watchlist articles out of the Yonhap Market+ feed, no key needed.

```python
watch = {"101000", "005930"}
for a in await yna.scrape_news(["market", "industry"]):
    if watch & set(a.tickers): print(f"{a.published_at:%H:%M}  {a.title}  {a.url}")
```

**News search for a company** — search by company name and print oldest first, with the source link (Naver terms).

```python
news = await naver.search_news("삼성전자", tickers=["005930"], since=date(2026, 11, 20))
for a in reversed(news):  # results are newest first
    print(f"{a.published_at:%m-%d %H:%M}  {a.title}  {a.original_url}")
```

**News and filings on one timeline** — both models share `published_at` (KST), `source` and `title`.

```python
news = await naver.search_news("삼성전자", tickers=["005930"], since=date(2026, 11, 20), limit=20)
filings = [d for d in await dart.scrape_disclosures(bgn_de="20261120") if d.ticker == "005930"]
for x in sorted([*news, *filings], key=lambda x: x.published_at): print(x.published_at.date(), x.source, x.title)
```

**A filing as LLM input** — fetch the document zip by receipt number and turn the tag-free body into a prompt. Pass `prompt` to whichever LLM SDK you use.

```python
d = next(d for d in await dart.scrape_disclosures() if not d.is_correction)
[doc, *_] = await dart.fetch_document(d.rcept_no)
prompt = f"Summarize this filing in three lines.\n\n# {d.title}\n\n{doc.text[:4000]}"
```
<!-- gallery:end -->

## Toss Caveats

Because Toss is an unofficial internal API, it may break or block requests without notice.

> **Blocked since about 2026-10-30:** Toss rejects requests without browser session cookies with `400 invalid-client-state`. A daily collector using this library last succeeded on 2026-10-29 17:23 KST and first failed on 10-30 17:10; a recheck on 2026-12-06 still got the same 400 for both the dashboard and per-ticker news. On that response `TossScraper` does not retry and raises `TossBlockedError` (a subclass of `TossResponseError`). It does not imitate a browser session to get around the block. Get news from `YonhapScraper` or `NaverNewsScraper`. If Toss opens up again, the behaviour below still applies.

- **6-digit codes only.** A leading `A` is stripped automatically; any other format raises `ValueError` before requesting.
- **1-indexed pages, max size 100.** `number=0` or `size=101` or higher raises `ValueError` before requesting.
- **10,000-item offset limit.** Toss returns HTTP 400 when `number × size` exceeds 10,000, covering less than 6 months for large-cap stocks.
- **`lastPage` is unreliable.** The scraper paginates until an empty page, deduplicates by `id`, and sorts newest-first.

See [Toss Caveats](docs/guide.en.md#toss-caveats) for the full list, response fields, and architecture diagram.

## Configuration

Keys come from environment variables. To pass one in code, use `get_disclosures(..., api_key="…")` or `DartScraper("key")`. Check your setup with `krx-news doctor`.

| Variable | Used for | When missing |
|---|---|---|
| `DART_API_KEY` | Filing lists and text, company-name lookup | `ValueError` explaining how to get a key |
| `DART_API_KEY_2`, `DART_API_KEY_3` | Backup keys; used once a key's daily quota (20,000 calls) runs out | Only the first key is used |
| `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | Naver news search | `NaverKeyMissingError` |
| `NO_COLOR` | Turns off CLI colours | Colours on a terminal |

Values you are most likely to change:

| Value | Default | Meaning |
|---|---|---|
| `get_disclosures(days=…)` | 1 | Days back, today included. Up to 3,660 with at most 10 tickers; 7 for more tickers or the whole market |
| `get_disclosures(include_corrections=…)` | `False` | Whether to include corrected filings |
| `get_news(feeds=…)` | `"market"` | Yonhap sections: `market`, `economy`, `industry`, `news` |
| `search_news(limit=…)` | 100 | Maximum Naver results (1–1,099) |
| `read_disclosure(max_chars=…)` | 8000 | The filing text is cut at this many characters |
| `Deduplicator(max_size=…)` | 50,000 | How many keys the polling dedup remembers |
| Scraper class `timeout`, `max_retries` | 15 s, 3 | Only 429 and 5xx are retried. `min_delay`/`max_delay` is the pause between requests (Yonhap 0.5–1 s) |

The library writes nothing to disk. Only the DART company list is kept in process memory, for a day.

## Layout and Development

```text
src/krx_news_client/
  easy.py         sync functions (get_news, get_disclosures, read_disclosure, search_news, find_company)
  queries.py      filing query rules shared by the CLI, MCP and sync functions
  companies.py    company name <-> stock code (DART company list)
  cli.py          krx-news command     doctor.py   key and network check
  mcp_server.py   MCP server for AI agents (DART only)
  frame.py        to_dataframe         dedup.py    Deduplicator     redact.py   key masking
  models/         NewsArticle, Disclosure, DisclosureDocument, Company
  scrapers/       base (HTTP, retries) · dart · yonhap · naver · toss
tests/            pytest + pytest-httpx mocks (README snippets are run too)
examples/         basic_usage.py, stock_alert.py, filings_to_csv.py
scripts/          documentation images (not shipped in the package)
```

To run from source (with [uv](https://docs.astral.sh/uv/)):

```bash
git clone https://github.com/younghwan91/krx-news-client.git && cd krx-news-client
uv run --extra dev pytest tests/ -q          # tests (mocked, no network)
uv run --extra dev ruff check src tests      # lint
uv run krx-news doctor                       # key and network check
uv run krx-news dart -t 삼성전자 -d 30        # a real DART call (needs DART_API_KEY)
```

Module call flows and the external API specs are in [ARCHITECTURE.md](ARCHITECTURE.md) (Korean). Contribution rules are in [CONTRIBUTING.md](CONTRIBUTING.md).

## Docs

| Doc | What's inside |
|---|---|
| [Guide](docs/guide.en.md) | Sync functions and DataFrames, company-name lookup, detailed Yonhap, Naver, DART and Toss usage, design rationale, response fields, architecture |
| [Architecture](ARCHITECTURE.md) | Module dependencies, call flows, external API, environment and error model specs (Korean) |
| [Comparison](docs/comparison.en.md) | Scope and code compared with calling OpenDART directly, Naver, pykrx and FinanceDataReader |
| [Filing title glossary](docs/glossary.en.md) | Common Korean DART filing title keywords to pass as `keyword` or `-k`, with English meanings, and the correction markers |
| [Examples](examples/) | Basic usage and stock alert polling examples, plus `filings_to_csv.py`, which saves a year of one company's filings as an Excel-friendly CSV |
| [Changelog](CHANGELOG.md) | Release history |

## Works Well With

| Repo | What it does |
|---|---|
| [kiwoom-client](https://github.com/younghwan91/kiwoom-client) | Python client for the Kiwoom REST API: quotes, flows, order book, orders, real-time WebSocket, MCP server |
| [krx-fundamentals-client](https://github.com/younghwan91/krx-fundamentals-client) | Collects Korean company fundamentals from DART, KRX and Naver into Pydantic models |
| [fin-checkup](https://github.com/younghwan91/fin-checkup) | Free tool that reads listed companies' financial statements as 17 traffic-light metrics, with formulas and thresholds shown; no investment advice |

## Contributing & Support

- Report bugs, ask questions, or suggest features on [GitHub Issues](https://github.com/younghwan91/krx-news-client/issues).
- Author: **Younghwan Chae (채영환)** · [GitHub @younghwan91](https://github.com/younghwan91) · [LinkedIn](https://www.linkedin.com/in/younghwan-chae/)

## License

Apache License 2.0 — see [LICENSE](LICENSE) for details.
