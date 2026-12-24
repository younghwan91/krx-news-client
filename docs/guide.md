# krx-news-client 가이드

처음 오셨다면 [README](../README.md)를 먼저 보세요. · [English](guide.en.md)

<!-- toc -->
- [상세 사용법](#상세-사용법)
- [터미널 CLI](#터미널-cli)
- [AI 에이전트(MCP) 설정](#ai-에이전트mcp-설정)
- [예제 갤러리](#예제-갤러리)
- [뉴스 소스와 이용 조건](#뉴스-소스와-이용-조건)
- [설정](#설정)
- [왜 이렇게 만들었나](#왜-이렇게-만들었나)
- [토스 사용 시 주의](#토스-사용-시-주의)
- [응답 필드](#응답-필드)
- [구조](#구조)
- [구조와 개발](#구조와-개발)
<!-- /toc -->

## 상세 사용법

### 동기 함수와 DataFrame

`await` 없이 한 번 부르고 끝나는 함수다. 스크립트와 Jupyter 어디서나 돈다(Jupyter처럼 이미 이벤트 루프가 도는 곳에서는 별도 스레드의 새 루프에서 돈다).

| 함수 | 돌려주는 것 | 키 |
|---|---|---|
| `get_news(tickers=["005930"])` | 연합뉴스 섹션 최신 기사 | 없음 |
| `get_disclosures(["삼성전자"], keyword="자기주식", days=365)` | DART 공시. 종목코드나 DART 회사명으로 거르고, 종목을 주면 최대 10년(전 종목은 7일)까지. 정정 공시는 기본으로 뺍니다 | `DART_API_KEY`([opendart.fss.or.kr](https://opendart.fss.or.kr/)에서 무료 발급) |
| `read_disclosure("20261126000830")` | 접수번호의 공시 원문 텍스트 | `DART_API_KEY` |
| `search_news("삼성전자", tickers=["005930"])` | 네이버 뉴스 검색 결과 | `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`([네이버 개발자 센터](https://developers.naver.com/apps/#/register)에서 "검색" API로 무료 발급) |
| `find_company("현대자동차")` | 상장사의 종목코드·DART 고유번호 | `DART_API_KEY` |

```python
from krx_news_client import find_company, get_disclosures, get_news, read_disclosure, search_news, to_dataframe

get_news(["market", "industry"], tickers=["005930"], limit=10)   # 연합뉴스, 키 없음
get_disclosures(["삼성전자", "000660"], keyword="자기주식", days=365)  # DART_API_KEY
read_disclosure("20261029800391", max_chars=4000)                 # 원문 텍스트
search_news("삼성전자", tickers=["005930"], limit=50)              # NAVER_CLIENT_ID·SECRET
find_company("현대자동차")                                         # Company(corp_code, name, stock_code, ...)

df = to_dataframe(get_disclosures(["삼성전자"], days=365))          # pip install 'krx-news-client[pandas]'
df.to_csv("삼성전자.csv", encoding="utf-8-sig")                     # 엑셀에서 한글이 깨지지 않게 BOM

import pandas as pd  # 다시 읽을 때 dtype 이 없으면 005930 이 5930 이 된다
pd.read_csv("삼성전자.csv", dtype={"ticker": str, "corp_code": str, "rcept_no": str}, parse_dates=["published_at"])
```

부를 때마다 연결을 새로 연다. 폴링 루프나 백필은 아래 비동기 클래스를 쓴다. `to_dataframe`의 시각 열은 KST 시간대를 그대로 가진다 -- naive로 바꾸면 DB에서 9시간 밀린다.

### 회사명으로 찾기

`get_disclosures`, CLI의 `-t`, MCP의 `ticker`는 종목코드 자리에 DART 회사명을 받는다. 이름은 DART 고유번호 목록(`corpCode.xml`, zip 3.6MB, 상장사 약 4천 곳)으로 푼다.

- **이름은 DART 정식 이름이다.** 띄어쓰기와 영문 대소문자는 무시한다. "현대차"는 없고 "현대자동차"가 있다. 못 찾으면 가까운 이름을 담은 `ValueError`를 낸다(`Did you mean: 현대차증권 (001500), 현대자동차 (005380)?`).
- **같은 이름이 둘이면 현재 법인을 고른다.** 옛 법인과 합병 뒤 법인이 같은 이름인 경우(삼성물산 000830·028260)다. DART 변경일이 가장 최근인 곳을 고르고, 변경일까지 같으면 고르지 않고 오류를 낸다.
- **종목코드는 숫자로 시작한다**(`0068Y0` 같은 새 코드 포함). 그래서 `SIMPAC`처럼 6자리 영문 이름을 코드로 오인하지 않는다. ETF·ETN 코드는 DART 공시 대상이 아니라고 알려 준다.
- **목록은 프로세스 메모리에 하루 둔다.** 디스크에는 쓰지 않는다. 처음 한 번 받는 데 1초 안팎이다.
- **종목이 10개 이하면 회사별로 검색한다.** `list.json`을 `corp_code`로 부르면 회사마다 보통 한 번 호출로 끝나고, DART의 3개월 기간 제한이 없어 `days`를 최대 3660(약 10년)까지 받는다. 종목이 없거나 11개 이상이면 전체 시장을 받아 거르고 최대 7일이다.

```python
from krx_news_client import CompanyDirectory, DartScraper
from krx_news_client.companies import load_companies

async with DartScraper.from_env() as dart:
    companies = await load_companies(dart)          # CompanyDirectory, 하루 캐시
    samsung = companies.resolve("삼성전자")          # Company(corp_code="00126380", stock_code="005930", ...)
    rows = await dart.scrape_disclosures(bgn_de="20160101", end_de="20261231", corp_code=samsung.corp_code)
```

### 연합뉴스 RSS

키가 필요 없다. 섹션 피드(`market` 마켓+, `economy`, `industry`, `news` 전체 최신)의 현재 스냅샷을 최신순으로 돌려준다. RSS에 본문은 없어 `content`는 비고 `summary`에 앞부분이 들어간다. `tickers`는 제목·요약의 `회사명[005930]` 표기에서 뽑는다 -- 표기가 없는 기사는 비어 있다(2026-12-06 기준 네 피드 401건 중 16건에만 있었다).

```python
async with YonhapScraper() as yna:
    articles = await yna.scrape_news(["market", "industry"])   # 피드 하나가 실패해도 나머지를 돌려준다
    strict = await yna.scrape_news(["market"], strict=True)     # 실패를 그대로 올린다
```

[RSS 안내](https://www.yna.co.kr/rss/index)에 따라 비상업적 개인 용도로만 쓸 수 있고, 피드에 "AI 학습 및 활용 금지"가 붙어 있다. MCP 서버에 넣지 않은 이유다.

### 네이버 검색 API

`NaverNewsScraper.from_env()`가 `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`을 읽는다(없으면 발급 방법을 담은 `NaverKeyMissingError`). 종목은 이름으로 찾는다 -- 6자리 코드로는 기사가 거의 걸리지 않는다.

```python
from datetime import date

async with NaverNewsScraper.from_env() as naver:
    news = await naver.search_news("삼성전자", tickers=["005930"], since=date(2026, 11, 20), limit=300)
```

- `limit`은 1~1099다(`start`가 1000까지라 그 너머는 넘길 수 없다). `since`를 주면 한 페이지가 통째로 그보다 오래됐을 때 더 넘기지 않는다.
- `tickers`는 결과에 붙일 종목코드다. 검색 결과가 그 종목 기사라는 보장이 없어서 자동으로 붙이지 않는다.
- 범위 밖 인자는 요청 전에 `ValueError`, API 오류는 `NaverAPIError`(401·403이면 키 안내 포함)다.
- [이용약관](https://developers.naver.com/products/terms/)상 결과를 저장·캐싱할 수 없고(서버 이력 조회용 최대 21일 예외), AI 입력이나 제3자 제공도 안 된다. 그래서 CLI `search`에는 `--csv`가 없다.

### DART: 폴링과 백필

```python
from krx_news_client import DartScraper

async with DartScraper(api_key="...") as scraper:   # 또는 DartScraper.from_env()
    disclosures = await scraper.scrape_disclosures()  # 기본: 어제~오늘(KST), 전체 시장

scraper = DartScraper(api_key=["key1", "key2", "key3"])  # 한도 초과 시 다음 키로 자동 전환
disclosures = await scraper.scrape_disclosures(
    bgn_de="20250101", end_de="20250331", corp_cls="Y"  # Y=코스피, K=코스닥, N=코넥스
)
```

한 회사만 볼 때는 `corp_code=`(위 [회사명으로 찾기](#회사명으로-찾기))를 넘기면 기간 제한 없이 그 회사 공시만 받는다. DART 원본 응답이 필요하면 `search_disclosures`(한 페이지)/`search_disclosures_all`(전 페이지)/`search_disclosures_range`(여러 해·여러 시장). DART는 기업을 지정하지 않은 검색을 **달력 3개월**로 제한하는데, `search_disclosures_range`가 `quarter_ranges`로 알아서 쪼갠다:

```python
rows = await scraper.search_disclosures_range(bgn_de="20160901", end_de="20260915", corp_cls=["Y", "K"])
docs = await scraper.fetch_document(rows[0]["rcept_no"])  # 공시 원문(document.xml) → docs[0].text
```

키는 로그에 남지 않는다 — `DartScraper`를 만들면 `httpx` 로거와 올리는 예외 메시지에서 `crtfc_key=…`가 `***`로 가려진다(로그 레벨은 그대로). 요청 URL을 직접 로그에 쓰는 코드는 `mask_secrets()`를 거치면 된다.

### 폴링

```python
from krx_news_client import Deduplicator

dedup = Deduplicator()
while True:
    for article in dedup.filter_new(await yna.scrape_news()):
        handle(article)
    await asyncio.sleep(180)
```

같은 스크레이퍼를 `asyncio.run`으로 여러 번 불러도 된다(이벤트 루프가 바뀌면 HTTP 클라이언트를 새로 만든다). 더 많은 예제는 [`examples/`](../examples/)에 있다.

### 토스: 본문·종목별 이력

> 2026-10-30 무렵부터(2026-11-26 처음 확인, 12-06 재확인) 토스가 세션 없는 요청을 막아 아래 호출은 `TossBlockedError`를 올린다. 뉴스는 `YonhapScraper`·`NaverNewsScraper`([연합뉴스 RSS](#연합뉴스-rss)·[네이버 검색 API](#네이버-검색-api))로 받는다.

```python
from datetime import date

async with TossScraper() as scraper:
    detail = await scraper.fetch_article_detail(articles[0].url)  # 본문 전체·감성 라벨·언론사 원문 URL
    raw = await scraper.fetch_article_detail_raw(articles[0].url)  # 같은 것을 원본 dict 로(본문 블록 구조 유지)
    history = await scraper.scrape_company_news(                  # 종목별 뉴스, 과거로 페이징
        "005930", since=date(2025, 6, 1), max_pages=20     # date 는 그날 00:00 KST
    )
    items, _ = await scraper.company_news_page("005930", number=1)  # 원본 dict 한 페이지
```

## 터미널 CLI

`pip install krx-news-client`(0.6.0 이상)로 설치했다면 `uvx krx-news-client` 대신 `krx-news`로 씁니다.

| 명령 | 하는 일 | 키 |
|---|---|---|
| `krx-news` (`news`) | 연합뉴스 섹션 최신 기사. `-t 005930`으로 종목만, `--json`으로 JSON. `-t 삼성전자`처럼 회사명은 `DART_API_KEY`가 있을 때 | 없음 |
| `krx-news watch` | 새 기사(60초마다)·공시(5분마다)를 처음 본 것만 찍습니다. `--json`이면 한 줄에 JSON 하나(JSON Lines)로 찍어 `jq`나 봇에 바로 넘깁니다. `Ctrl+C`로 끝냅니다 | 공시는 `DART_API_KEY` |
| `krx-news dart -k 자기주식` | 최근 공시를 종목·제목 키워드·시장으로 거릅니다. 정정 공시는 기본으로 뺍니다 | `DART_API_KEY` |
| `krx-news dart -t 현대자동차 -d 365` | 한 종목의 1년치 공시. 종목을 주면 최대 10년까지 봅니다. 화면과 `--json`은 최신 30건까지라(`news`·`search`는 20건) 더 보려면 `-n 1000`처럼 늘립니다 | `DART_API_KEY` |
| `krx-news dart -t 삼성전자 --since 2026-01-01` | 며칠인지 세는 대신 그 날짜부터 오늘(KST)까지 봅니다. `-d`와 같이 쓸 수 없고 기간 제한은 `-d`와 같습니다 | `DART_API_KEY` |
| `krx-news dart -t 삼성전자 -d 365 --csv 삼성전자.csv` | 결과를 엑셀에서 바로 열리는 CSV로 저장합니다(`news`도 됩니다). `-n`을 주지 않으면 전부 저장합니다. `=`·`-` 등으로 시작하는 칸은 수식으로 실행되지 않게 앞에 `'`를 붙입니다 | `DART_API_KEY` |
| `krx-news doc 20261126000830` | 접수번호의 공시 원문을 태그 걷어낸 텍스트로 | `DART_API_KEY` |
| `krx-news search 삼성전자` | 네이버 뉴스 검색, 원문 링크와 함께 | `NAVER_CLIENT_ID`·`_SECRET` |
| `krx-news doctor` | 키·네트워크·선택 설치를 점검하고, 빠진 키는 발급처와 OS에 맞는 설정 명령(Windows는 PowerShell)을 보여 줍니다. 키 값은 찍지 않습니다 | 없음 |

## AI 에이전트(MCP) 설정

Claude Code에서는 한 줄로 등록합니다.

```bash
claude mcp add krx-news -e DART_API_KEY=발급받은키 -- uvx --from 'krx-news-client[mcp]' krx-news-client-mcp
```

<!-- mcp-configs:start -->
<details>
<summary>Claude Desktop · Cursor · VS Code 설정</summary>

세 클라이언트 모두 [uv](https://docs.astral.sh/uv/getting-started/installation/)가 설치돼 있어야 합니다(`uvx`가 패키지를 받아 실행합니다). macOS의 Claude Desktop이 `uvx`를 못 찾으면 `"command"`에 `which uvx`로 나온 전체 경로를 넣으세요.

**Claude Desktop** — 설정 → 개발자 → 설정 편집으로 `claude_desktop_config.json`을 엽니다(macOS `~/Library/Application Support/Claude/`, Windows `%APPDATA%\Claude\`). 저장한 뒤 앱을 완전히 껐다 켭니다.

```json
{
  "mcpServers": {
    "krx-news": {
      "command": "uvx",
      "args": ["--from", "krx-news-client[mcp]", "krx-news-client-mcp"],
      "env": { "DART_API_KEY": "발급받은키" }
    }
  }
}
```

**Cursor** — `~/.cursor/mcp.json`(모든 프로젝트) 또는 프로젝트의 `.cursor/mcp.json`에 넣습니다.

```json
{
  "mcpServers": {
    "krx-news": {
      "command": "uvx",
      "args": ["--from", "krx-news-client[mcp]", "krx-news-client-mcp"],
      "env": { "DART_API_KEY": "발급받은키" }
    }
  }
}
```

**VS Code** — 프로젝트의 `.vscode/mcp.json`에 넣습니다. 키는 처음 실행할 때 물어보고 VS Code가 보관하므로 파일에 남지 않습니다.

```json
{
  "inputs": [
    { "type": "promptString", "id": "dart-key", "description": "DART API 키 (opendart.fss.or.kr)", "password": true }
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

| 도구 | 하는 일 |
|---|---|
| `recent_disclosures` | 공시를 종목코드나 회사명·제목 키워드(`유상증자`·`자기주식`·`공급계약`)·시장으로 거릅니다. 종목을 주면 최대 10년, 전 종목은 7일까지 |
| `read_disclosure` | 접수번호로 공시 원문 텍스트를 읽습니다(`max_chars`까지) |
| 프롬프트 `disclosure_briefing` | 한 종목의 최근 주요 공시를 원문까지 읽고 건마다 세 줄로 정리합니다 |

"에코프로 이번 주 공시 원문까지 읽고 무엇이 결정됐는지 정리해 줘"처럼 물으면 됩니다. 뉴스 도구는 일부러 넣지 않았습니다. 연합뉴스 RSS는 "AI 학습 및 활용 금지"이고, 네이버 검색 API 약관은 결과를 AI 입력으로 쓰지 못하게 합니다([뉴스 소스와 이용 조건](#뉴스-소스와-이용-조건)). 모든 도구는 읽기 전용입니다.

## 예제 갤러리

아래 조각은 `async with DartScraper.from_env() as dart, YonhapScraper() as yna, NaverNewsScraper.from_env() as naver:` 안에서 실행합니다(`from datetime import date`, `from krx_news_client import DartScraper, Deduplicator, NaverNewsScraper, YonhapScraper`). 모든 조각은 [`tests/test_readme_gallery.py`](../tests/test_readme_gallery.py)가 목 응답으로 매번 실행해 확인합니다.

<!-- gallery:start -->
**관심 종목 공시 알림** — 폴링 루프 한 바퀴. 새 공시만, 정정 공시는 빼고 받습니다.

```python
watch, seen = {"005930", "000660"}, Deduplicator()
for d in seen.filter_new(await dart.scrape_disclosures()):
    if d.ticker in watch and not d.is_correction: print(d.company, d.title, d.url)
```

**관심 종목 속보** — 키 없이 연합뉴스 마켓+ 피드에서 관심 종목 기사만 고릅니다.

```python
watch = {"101000", "005930"}
for a in await yna.scrape_news(["market", "industry"]):
    if watch & set(a.tickers): print(f"{a.published_at:%H:%M}  {a.title}  {a.url}")
```

**종목 뉴스 검색** — 종목명으로 찾아 오래된 순으로 찍습니다. 출처 링크를 함께 보여 줍니다(네이버 약관).

```python
news = await naver.search_news("삼성전자", tickers=["005930"], since=date(2026, 11, 20))
for a in reversed(news):  # 결과는 최신순
    print(f"{a.published_at:%m-%d %H:%M}  {a.title}  {a.original_url}")
```

**뉴스와 공시를 한 타임라인으로** — 두 모델이 `published_at`(KST)·`source`·`title`을 같은 이름으로 가집니다.

```python
news = await naver.search_news("삼성전자", tickers=["005930"], since=date(2026, 11, 20), limit=20)
filings = [d for d in await dart.scrape_disclosures(bgn_de="20261120") if d.ticker == "005930"]
for x in sorted([*news, *filings], key=lambda x: x.published_at): print(x.published_at.date(), x.source, x.title)
```

**공시 원문을 LLM 입력으로** — 접수번호로 원문 zip을 받아 태그를 걷어낸 본문을 프롬프트로 만듭니다. 만든 `prompt`를 쓰는 LLM SDK에 넘기면 됩니다.

```python
d = next(d for d in await dart.scrape_disclosures() if not d.is_correction)
[doc, *_] = await dart.fetch_document(d.rcept_no)
prompt = f"다음 공시를 세 줄로 요약해 줘.\n\n# {d.title}\n\n{doc.text[:4000]}"
```
<!-- gallery:end -->

## 뉴스 소스와 이용 조건

뉴스는 남의 콘텐츠라 소스마다 쓸 수 있는 범위가 다릅니다. 라이브러리는 요청만 대신하고, 아래 조건을 지키는 것은 호출하는 쪽의 몫입니다(2026-11-26 각 공식 페이지에서 확인).

- **연합뉴스 RSS**는 `robots.txt`가 `/rss/`를 허용합니다. [RSS 안내](https://www.yna.co.kr/rss/index)에 따라 **비상업적 블로그와 개인 용도로만** 쓸 수 있고, 피드에 "무단 전재-재배포, AI 학습 및 활용 금지"가 붙어 있습니다. 상업적 이용은 연합뉴스와 따로 협의해야 합니다.
- **네이버 검색 API**는 [이용약관](https://developers.naver.com/products/terms/)상 네이버 검색결과임과 원본 출처·링크를 표시해야 하고, 결과를 **저장·캐싱할 수 없으며**(서버 이력 조회용 최대 21일 예외), **AI 입력·학습에 쓰거나 제3자에게 제공할 수 없습니다.** 장기 적재나 백테스트 데이터로는 맞지 않습니다.
- **DART**는 금융감독원 공식 Open API라 공시 데이터를 저장·분석하는 용도에 씁니다. LLM 입력이나 백테스트 적재가 필요하면 DART 공시를 쓰세요.
- 네이버 금융 페이지(`finance.naver.com`)는 robots가 `Disallow: /`라 이 라이브러리가 긁지 않습니다. 구글 뉴스 RSS(`news.google.com/rss`)도 robots가 막고 있어 넣지 않았습니다.

## 설정

키는 모두 환경 변수로 넣습니다. 코드에 직접 넘기려면 `get_disclosures(..., api_key="…")`나 `DartScraper("키")`를 씁니다. 설정한 뒤에는 `krx-news doctor`로 확인합니다.

| 환경 변수 | 쓰는 곳 | 없을 때 |
|---|---|---|
| `DART_API_KEY` | 공시 목록·원문, 회사명 검색 | `_2`·`_3`도 없으면 발급 방법을 담은 `ValueError` |
| `DART_API_KEY_2`, `DART_API_KEY_3` | 추가 키. 요청마다 모든 키를 번갈아 쓰고, 일일 한도(키당 2만 건)를 다 쓴 키는 건너뜁니다 | 있는 키만 씁니다 |
| `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | 네이버 뉴스 검색 | `NaverKeyMissingError` |
| `NO_COLOR` | CLI 출력의 색을 끕니다 | 터미널이면 색을 씁니다 |

자주 바꾸는 값은 다음과 같습니다.

| 값 | 기본 | 뜻 |
|---|---|---|
| `get_disclosures(days=…)` | 1 | 오늘 포함 며칠 전까지. 종목을 10개까지 주면 최대 3,660일, 그보다 많거나 전 종목이면 7일 |
| `get_disclosures(include_corrections=…)` | `False` | 정정 공시를 넣을지 |
| `get_news(feeds=…)` | `"market"` | 연합뉴스 섹션: `market`·`economy`·`industry`·`news` |
| `search_news(limit=…)` | 100 | 네이버 검색 최대 건수(1~1,099) |
| `read_disclosure(max_chars=…)` | 8000 | 원문을 이 글자 수에서 자릅니다 |
| `Deduplicator(max_size=…)` | 50,000 | 폴링 중복 제거가 기억하는 최대 건수 |
| 스크레이퍼 클래스의 `timeout`·`max_retries` | 15초·3회 | 429·5xx와 연결 오류·타임아웃을 재시도합니다. 다른 4xx는 바로 실패합니다. `min_delay`·`max_delay`는 요청 사이 대기(연합뉴스 0.5~1초) |

라이브러리는 디스크에 아무것도 쓰지 않습니다. DART 회사 목록만 프로세스 메모리에 하루 동안 둡니다.

## 왜 이렇게 만들었나

- **서버가 아니라 라이브러리다.** 스케줄러·캐시·저장 계층이 없다. 호출한 프로세스 안에서 그때그때 매체에 요청해 정규화된 결과를 돌려주고, 저장은 호출자 몫이다([quant-airflow](https://github.com/younghwan91/quant-airflow)가 이 라이브러리로 수집해 TimescaleDB에 적재한다). [kiwoom-client](https://github.com/younghwan91/kiwoom-client)와 같은 성격이다.
- **조용한 0건보다 예외가 낫다.** 결과가 백테스트·실매매 입력이라 빈 결과가 "그날 뉴스 없음"으로 굳으면 데이터에 구멍이 난다. 종목별 뉴스 응답의 형식 변화는 `TossResponseError`(대시보드 피드는 기본 `strict=False`라 실패한 피드를 건너뛰고, `strict=True`면 예외), 잘못된 인자는 `ValueError`, DART 한도 소진은 `DartQuotaExceededError`로 올려 "공시 없음"(status=013)과 "한도 초과"(status=020)를 구분한다.
- **엄격 경로와 관용 경로를 섞지 않는다.** `search_disclosures*`는 `DartAPIError`를 그대로 올리고(백필용), `scrape_disclosures`는 오류 페이지에서 로그를 남기고 그때까지 모은 결과를 돌려준다(실시간 폴링용).
- **뉴스·공시 전용이다.** 토스의 수급·호가·AI 시그널·실시간 순위는 넣지 않는다. 수급·호가는 공식 API가 있고, 시그널·순위는 과거 시점 재현이 안 된다.
- **시각은 전부 KST, tz 포함.** 티커는 한국 종목 6자리로 통일한다.

## 토스 사용 시 주의

> **2026-10-30 무렵부터 차단:** 토스가 브라우저 세션 쿠키 없는 요청을 `400 invalid-client-state`로 거절합니다. 이 라이브러리로 매일 수집하던 곳에서 마지막 성공이 2026-10-29 17:23(KST), 첫 실패가 10-30 17:10이었고, 2026-12-06 재확인 때도 대시보드·종목별 뉴스 모두 같은 400이었습니다. `TossScraper`는 이 응답을 받으면 재시도하지 않고 `TossBlockedError`(`TossResponseError`의 하위 클래스)를 올립니다. 세션을 흉내 내 우회하지 않습니다. 뉴스는 `YonhapScraper`나 `NaverNewsScraper`로 받으세요. 토스가 다시 열리면 아래 동작이 그대로 쓰입니다.

토스는 **비공식 내부 API**라 예고 없이 막히거나 형식이 바뀔 수 있다. 종목별 뉴스(`/api/v2/news/companies/{code}`)에서 직접 확인한 함정은 다음과 같다(2026-09-15, 2026-10-05).

- **코드는 6자리만** 받는다. `A005930`이나 ISIN을 넣으면 토스는 오류 없이 0건을 준다. 그래서 라이브러리가 `A` 접두어는 벗기고, 그 외 형식이면 `ValueError`를 낸다.
- **페이지 번호는 1부터** 시작한다. `number=0`이면 토스가 400을 주므로 호출 전에 `ValueError`를 낸다.
- **페이지 크기는 100까지.** `size=101` 이상이면 토스가 오류 없이 빈 페이지를 준다. 그래서 `ValueError`를 낸다.
- **오프셋 한계가 10,000건이다.** `number × size`가 이를 넘으면 토스가 400(`pagination-limit`)을 준다. 페이지 수가 아니라 오프셋 기준이라 `size`를 줄여도 더 과거로는 못 간다. `scrape_company_news`는 그 직전에서 경고 로그를 남기고 멈추고, `company_news_page`는 요청 전에 `ValueError`를 낸다. 대형주는 10,000건이 6개월에 못 미친다.
- **`lastPage`를 믿을 수 없다.** 페이지가 `size`보다 몇 건만 모자라도 뒤에 페이지가 남아 있는데 `True`가 온다. 그래서 `scrape_company_news`는 빈 페이지가 나올 때까지 넘긴다.
- **순서가 대략적이다.** 페이지 안에서도 정렬돼 있지 않고, 이웃 페이지끼리 시각이 하루쯤 겹친다. 그래서 `since`는 페이지 전체가 그보다 오래됐을 때만 멈추는 조건으로 쓰고, 결과는 id로 중복을 걷어낸 뒤 최신순으로 정렬해 돌려준다.
- **시장 전체 기사가 섞인다.** "코스피 마감" 같은 기사는 `stockCodes`가 없으므로 `tickers`가 비어 있다.

요청 간격은 토스가 0.5~1.5초 무작위 지연(`BaseScraper` 기본은 0.5~2.0초)이다. 비공식 API라 보수적으로 두는 편이 차단 위험이 낮기 때문이다. 속도가 필요하면 `scraper.min_delay`와 `scraper.max_delay`로 조절한다. DART는 공식 API이고 일한도만 제약이라 지연이 0이다.

## 응답 필드

`NewsArticle`

| 필드 | 설명 |
|---|---|
| `id` | 고유 ID (`{source}:{url의 md5 12자}`) |
| `source` | 소스 (`dart`/`yonhap`/`naver`/`toss`) |
| `category` | `disclosure`/`market`/`stock`/`economy`/`analysis`/`breaking` |
| `title` | 제목 |
| `url` | 원문 링크 |
| `content` | 본문 (`fetch_article_detail`·`scrape_company_news`에서 채워짐) |
| `summary` | 요약 |
| `tickers` | 관련 종목코드 목록. 한국 종목은 6자리(e.g. `005930`), 해외 종목은 토스 원본 코드 |
| `author` | 작성자·언론사 |
| `published_at` | 발행 시각 (KST, tz 포함) |
| `collected_at` | 수집 시각 |
| `news_id` | 소스의 기사 ID (연합뉴스·토스) |
| `nation` | 기사 대상 시장 (`KR`/`US`) |
| `sentiment` | 토스 감성 라벨 (상세 조회 시) |
| `original_url` | 언론사 원문 URL (연합뉴스·네이버, 토스는 상세 조회 시) |

`Disclosure`는 `id`·`source`·`title`·`url`·`published_at`·`collected_at`은 같고, `category`·`content`·`summary`·`tickers`·`author`는 없는 대신 다음이 있다.

| 필드 | 설명 |
|---|---|
| `company` · `ticker` | 회사명 · 종목코드 (비상장이면 빈 문자열) |
| `disclosure_type` | 공시 제목(`report_nm`) 그대로 |
| `rcept_no` | 접수번호 — 같은 날 공시의 순서, 중복 제거 키 |
| `corp_code` · `corp_cls` | DART 고유번호 · 법인구분(`Y`/`K`/`N`/`E`) |
| `rm` | DART 비고 |
| `is_correction` | `[기재정정]`·`[첨부정정]` 등으로 시작하는 정정 공시인가 |

`published_at`은 접수**일**의 00:00 KST다 — DART 목록 API에는 접수 시각이 없다.

## 구조

```mermaid
flowchart LR
    Caller["파이썬 코드 · krx-news CLI\n· MCP 서버"]

    subgraph Client["krx-news-client"]
        direction TB
        Easy["easy.py (동기)\nget_news · get_disclosures\nread_disclosure · search_news\nfind_company"]
        Queries["queries.py · companies.py\n회사명 → 종목코드·corp_code\n회사별 / 전체 시장 검색"]
        Yonhap["YonhapScraper"]
        Naver["NaverNewsScraper"]
        Dart["DartScraper"]
        Toss["TossScraper\n(2026-10-30 무렵부터 차단)"]
        Base["BaseScraper\n간격 조절 · 재시도 · 429 백오프"]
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

    YnaAPI[("연합뉴스 RSS\n(키 없음)")]
    NaverAPI[("네이버 검색 API\n(무료 키)")]
    DartAPI[("DART Open API\nlist.json · document.xml\n· corpCode.xml")]
    TossAPI[("토스증권\n(비공식 내부 API)")]

    Caller --> Client
    Base --> YnaAPI
    Base --> NaverAPI
    Base --> DartAPI
    Base --> TossAPI
```

`BaseScraper`가 재시도(429·5xx·연결 오류)·429 백오프 등 공통 처리를 맡고, 각 스크레이퍼는 매체 응답을 파싱해 정규화된 스키마로 바꾸는 일만 한다.

## 구조와 개발

```text
src/krx_news_client/
  easy.py         동기 함수 (get_news, get_disclosures, read_disclosure, search_news, find_company)
  queries.py      CLI·MCP·동기 함수가 함께 쓰는 공시 조회 규칙
  companies.py    회사명 ↔ 종목코드 (DART 회사 목록)
  cli.py          krx-news 명령        doctor.py   키·네트워크 점검
  mcp_server.py   AI 에이전트용 MCP 서버 (DART 전용)
  frame.py        to_dataframe         dedup.py    Deduplicator     redact.py   키 가리기
  models/         NewsArticle, Disclosure, DisclosureDocument, Company
  scrapers/       base(HTTP·재시도) · dart · yonhap · naver · toss
tests/            pytest + pytest-httpx 목 응답 (README 코드 조각도 실행합니다)
examples/         basic_usage.py, stock_alert.py, filings_to_csv.py
scripts/          문서 그림 생성 (배포 패키지에는 들어가지 않습니다)
```

소스에서 바로 돌려 보려면 다음과 같이 합니다([uv](https://docs.astral.sh/uv/) 기준).

```bash
git clone https://github.com/younghwan91/krx-news-client.git && cd krx-news-client
uv run --extra dev pytest tests/ -q          # 테스트 (네트워크 없이 목 응답)
uv run --extra dev ruff check src tests      # 린트
uv run krx-news doctor                       # 키·네트워크 점검
uv run krx-news dart -t 삼성전자 -d 30        # 실제 DART 호출 (DART_API_KEY 필요)
```

모듈 사이 호출 흐름과 외부 API 명세는 [ARCHITECTURE.md](../ARCHITECTURE.md)에 있습니다. 기여 규칙은 [CONTRIBUTING.md](../CONTRIBUTING.md)를 보세요.
