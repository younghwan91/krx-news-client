<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/brand/wordmark-dark.svg">
  <img alt="krx-news-client" src="docs/images/brand/wordmark-light.svg" width="272" height="52">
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

Runs as-is in a script or in Jupyter. Latest Yonhap Market+ articles appear newest first, and any `Company[code]` mention lands in `tickers` (actual output from 2026-11-26).

```text
11-26 19:49 ['101000'] KS인더스트리, 50억원 유상증자…프라임라이트투자조합1호에 제3자배정
11-26 18:54 [] 자본시장개혁기구 수장에 메리츠 김용범…민간에 전권 부여(종합)
11-26 18:35 [] 무디스 "AI확산에 동일 산업 내 기업 간 신용도 격차 확대될 것"
```

DART filings and full text (`get_disclosures`, `read_disclosure`, `find_company`) need a free `DART_API_KEY` ([opendart.fss.or.kr](https://opendart.fss.or.kr/)); Naver news search (`search_news`) needs `NAVER_CLIENT_ID` and `NAVER_CLIENT_SECRET` ([Naver Developers](https://developers.naver.com/apps/#/register)). Company names use DART's formal Korean names; short forms raise `ValueError` with close candidates.

```python
from krx_news_client import get_disclosures, to_dataframe

df = to_dataframe(get_disclosures(["삼성전자"], days=365))   # pip install 'krx-news-client[pandas]', keeps KST tz
```

For polling loops or backfills, use the async classes (`DartScraper`, `YonhapScraper`, `NaverNewsScraper`); see the [Examples Gallery](docs/guide.en.md#examples-gallery).

## In Your Terminal

One line, nothing to install. With no key at all you get the latest Yonhap Market+ articles.

<img alt="Real terminal output of krx-news watch and krx-news dart: Yonhap articles and DART filings for a watched stock, and a list of buyback filings" src="docs/images/cli-demo.png" width="100%">

```bash
uvx krx-news-client                         # latest Yonhap Market+ articles (no key)
uvx krx-news-client watch -t 005930 000660  # one line per new article or filing for your watch list
```

After `pip install krx-news-client` (0.6.0+), run `krx-news` directly. Commands include `krx-news dart -k 자기주식` (filter filings), `krx-news doc 20261126000830` (filing text), `krx-news search 삼성전자` (news search), and `krx-news doctor` (check keys and network); `--since`, `--csv`, and `--json` options are in the [Guide](docs/guide.en.md#terminal-cli).

## AI Agents (MCP)

<!-- mcp-name: io.github.younghwan91/krx-news-client (MCP registry PyPI ownership check, see server.json) -->

A built-in read-only MCP server lets agents such as Claude or Cursor find DART filings and **read the filing text itself**.

```bash
claude mcp add krx-news -e DART_API_KEY=your-key -- uvx --from 'krx-news-client[mcp]' krx-news-client-mcp
```

Provides `recent_disclosures`, `read_disclosure`, and prompt `disclosure_briefing` (news sources are excluded because their terms forbid AI use). For Claude Desktop, Cursor, and VS Code JSON configs, see the [Guide](docs/guide.en.md#ai-agents-mcp-setup).

Financial statements are handled by [fin-checkup](https://github.com/younghwan91/fin-checkup) — an MCP server that reads 17 financial ratios with their formulas, no DART API key needed.

## What It Does

| Source | Data | Collection Method | Key |
|---|---|---|---|
| DART (dart.fss.or.kr) | Disclosure list & full text | Official Open API | Required (free) |
| Yonhap News (yna.co.kr) | Latest articles per section (Market+, economy, industry, all) | Public RSS | None |
| Naver Search API (openapi.naver.com) | News search by keyword or company name | Official Open API | Required (free) |
| Toss Securities (tossinvest.com) | Dashboard & per-ticker news, article body | Unofficial internal API | **Blocked since about 2026-10-30** |

- **Several sources, one schema.** `Disclosure` and `NewsArticle` share `id`, `source`, `title`, `url`, and `published_at` (tz-aware KST).
- **Exceptions instead of silent zeros.** Raises `TossBlockedError` on Toss blocks, `NaverKeyMissingError` or `ValueError` on missing keys, `ValueError` before bad paging requests, and `DartQuotaExceededError` on daily quota exhaustion.
- **Per-company news search and deduplication.** `NaverNewsScraper.search_news()` pages newest-first up to 1,099 items, and `Deduplicator` yields only unseen records.
- **Separate DART polling and backfill paths.** `scrape_disclosures()` handles multi-key rotation and tolerant polling, while `search_disclosures*()` and `fetch_document()` provide strict backfilling.

See the [Guide](docs/guide.en.md#detailed-usage) and [`examples/`](examples/) for full examples, and [Compared with other approaches](docs/comparison.en.md) for differences from OpenDART, Naver, pykrx, and FinanceDataReader.

## Caveats

- **Toss Securities has been blocked since about 2026-10-30.** Requests without browser session cookies fail with `400 invalid-client-state` (`TossBlockedError`). Use `YonhapScraper` or `NaverNewsScraper` for news ([Toss Caveats](docs/guide.en.md#toss-caveats)).
- **Yonhap RSS is for non-commercial personal use only.** Unauthorized redistribution and AI training or use are forbidden.
- **Naver Search API forbids storing, caching, AI input, and third-party sharing.** Attribution and source links are required; it does not suit long-term storage or backtesting.
- **Use DART filings for storage, backtesting, or LLM input.** Full terms, environment variables, and defaults are in [News Sources and Terms of Use](docs/guide.en.md#news-sources-and-terms-of-use) and [Configuration](docs/guide.en.md#configuration).

## Docs

| Doc | What's inside |
|---|---|
| [Guide](docs/guide.en.md) | Sync functions and DataFrames, company-name lookup, Terminal CLI and MCP configs, Examples Gallery, terms and configuration, Toss caveats, response fields, layout |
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

- See [CONTRIBUTING.md](CONTRIBUTING.md) for dev setup, tests, and commit rules, or start with a [good first issue](https://github.com/younghwan91/krx-news-client/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).
- Report bugs, ask questions, or suggest features on [GitHub Issues](https://github.com/younghwan91/krx-news-client/issues).
- Author: **Younghwan Chae (채영환)** · [GitHub @younghwan91](https://github.com/younghwan91) · [LinkedIn](https://www.linkedin.com/in/younghwan-chae/)

## License

Apache License 2.0 — see [LICENSE](LICENSE) for details.
