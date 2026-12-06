<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/brand/wordmark-dark.svg">
  <img alt="krx-news-client" src="docs/images/brand/wordmark-light.svg" height="52">
</picture>

# krx-news-client

**DART 공시와 한국 증시 뉴스(연합뉴스 RSS·네이버 검색 API)를 한 스키마로 받는 Python 클라이언트입니다.**

회사명으로 공시를 찾고 원문까지 읽으며, 키 없는 뉴스 피드와 종목 뉴스 검색도 씁니다. `await` 없는 파이썬 세 줄로도, 터미널에서 `uvx krx-news-client` 한 줄로도, AI 에이전트의 [MCP 서버](#ai-에이전트mcp)로도 쓸 수 있습니다.

[![CI](https://github.com/younghwan91/krx-news-client/actions/workflows/ci.yml/badge.svg)](https://github.com/younghwan91/krx-news-client/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/github/license/younghwan91/krx-news-client)](LICENSE)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-younghwan--chae-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/younghwan-chae/)

[문서](docs/guide.md) · [예제](examples/) · [English](README.en.md) · [이슈 제보](https://github.com/younghwan91/krx-news-client/issues)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.png">
  <img alt="다섯 회사를 회사명으로 조회한 90일치 DART 공시를 종류별 색으로 찍은 타임라인과, 그중 한 공시의 레코드와 원문 항목을 보여 주는 카드 두 장" src="docs/images/hero-light.png" width="100%">
</picture>

<p align="center"><sub>회사명으로 90일치 공시를 받고, 그중 한 건의 원문에서 배당금총액·기준일을 읽었습니다. 2026-12-06 실제 DART 실행 결과입니다(<code>scripts/make_hero.py</code>).</sub></p>

## 빠른 시작

```bash
pip install krx-news-client   # Python 3.11 이상
```

```python
from krx_news_client import get_news

for a in get_news(limit=3):   # 키 없음 (연합뉴스 마켓+ RSS)
    print(f"{a.published_at:%m-%d %H:%M}", a.tickers, a.title)
```

스크립트와 Jupyter 어디서나 그대로 실행됩니다. 연합뉴스 마켓+ 최신 기사가 최신순으로 나오고, 기사에 `회사명[종목코드]` 표기가 있으면 `tickers`에 담깁니다. 2026-11-26 실제 실행 결과입니다.

```text
11-26 19:49 ['101000'] KS인더스트리, 50억원 유상증자…프라임라이트투자조합1호에 제3자배정
11-26 18:54 [] 자본시장개혁기구 수장에 메리츠 김용범…민간에 전권 부여(종합)
11-26 18:35 [] 무디스 "AI확산에 동일 산업 내 기업 간 신용도 격차 확대될 것"
```

| 함수 | 돌려주는 것 | 키 |
|---|---|---|
| `get_news(tickers=["005930"])` | 연합뉴스 섹션 최신 기사 | 없음 |
| `get_disclosures(["삼성전자"], keyword="자기주식", days=365)` | DART 공시. 종목코드나 DART 회사명으로 거르고, 종목을 주면 최대 10년(전 종목은 7일)까지. 정정 공시는 기본으로 뺍니다 | `DART_API_KEY`([opendart.fss.or.kr](https://opendart.fss.or.kr/)에서 무료 발급) |
| `read_disclosure("20261126000830")` | 접수번호의 공시 원문 텍스트 | `DART_API_KEY` |
| `search_news("삼성전자", tickers=["005930"])` | 네이버 뉴스 검색 결과 | `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`([네이버 개발자 센터](https://developers.naver.com/apps/#/register)에서 "검색" API로 무료 발급) |
| `find_company("현대자동차")` | 상장사의 종목코드·DART 고유번호 | `DART_API_KEY` |

회사명은 DART의 정식 이름입니다. "현대차"처럼 줄인 이름을 넣으면 `현대자동차 (005380)` 같은 후보를 담아 `ValueError`가 납니다.

pandas를 쓴다면 결과를 그대로 DataFrame으로 바꿉니다(`pip install 'krx-news-client[pandas]'`). 시각 열은 KST 시간대를 그대로 가집니다.

```python
from krx_news_client import get_disclosures, to_dataframe

df = to_dataframe(get_disclosures(["삼성전자"], days=365))   # 삼성전자 1년치 공시
```

이 함수들은 부를 때마다 연결을 새로 엽니다. 폴링 루프처럼 여러 번 부르거나 백필을 돌릴 때는 비동기 클래스(`DartScraper`·`YonhapScraper`·`NaverNewsScraper`)를 씁니다(아래 [예제 갤러리](#예제-갤러리)).

## 터미널에서 바로

설치 없이 한 줄로 실행합니다. 키가 없어도 연합뉴스 마켓+ 최신 기사가 나옵니다.

<img alt="krx-news watch 와 krx-news dart 의 실제 터미널 출력: 관심 종목의 연합뉴스 기사와 DART 공시, 자기주식 공시 목록" src="docs/images/cli-demo.png" width="100%">

```bash
uvx krx-news-client                         # 연합뉴스 마켓+ 최신 기사 (키 없음)
uvx krx-news-client watch -t 005930 000660  # 관심 종목의 새 기사·공시가 뜰 때마다 한 줄씩
```

`pip install krx-news-client`(0.6.0 이상)로 설치했다면 같은 명령을 `krx-news`로 씁니다.

| 명령 | 하는 일 | 키 |
|---|---|---|
| `krx-news` (`news`) | 연합뉴스 섹션 최신 기사. `-t 005930`으로 종목만, `--json`으로 JSON. `-t 삼성전자`처럼 회사명은 `DART_API_KEY`가 있을 때 | 없음 |
| `krx-news watch` | 새 기사(60초마다)·공시(5분마다)를 처음 본 것만 찍습니다. `--json`이면 한 줄에 JSON 하나(JSON Lines)로 찍어 `jq`나 봇에 바로 넘깁니다. `Ctrl+C`로 끝냅니다 | 공시는 `DART_API_KEY` |
| `krx-news dart -k 자기주식` | 최근 공시를 종목·제목 키워드·시장으로 거릅니다. 정정 공시는 기본으로 뺍니다 | `DART_API_KEY` |
| `krx-news dart -t 현대자동차 -d 365` | 한 종목의 1년치 공시. 종목을 주면 최대 10년까지 봅니다 | `DART_API_KEY` |
| `krx-news dart -t 삼성전자 --since 2026-01-01` | 며칠인지 세는 대신 그 날짜부터 오늘(KST)까지 봅니다. `-d`와 같이 쓸 수 없고 기간 제한은 `-d`와 같습니다 | `DART_API_KEY` |
| `krx-news dart -t 삼성전자 -d 365 --csv 삼성전자.csv` | 결과를 엑셀에서 바로 열리는 CSV로 저장합니다(`news`도 됩니다). `=`·`-` 등으로 시작하는 칸은 수식으로 실행되지 않게 앞에 `'`를 붙입니다 | `DART_API_KEY` |
| `krx-news doc 20261126000830` | 접수번호의 공시 원문을 태그 걷어낸 텍스트로 | `DART_API_KEY` |
| `krx-news search 삼성전자` | 네이버 뉴스 검색, 원문 링크와 함께 | `NAVER_CLIENT_ID`·`_SECRET` |
| `krx-news doctor` | 키·네트워크·선택 설치를 점검하고, 빠진 키는 발급처와 OS에 맞는 설정 명령(Windows는 PowerShell)을 보여 줍니다. 키 값은 찍지 않습니다 | 없음 |

## AI 에이전트(MCP)

<!-- mcp-name: io.github.younghwan91/krx-news-client (MCP registry PyPI ownership check, see server.json) -->

Claude·Cursor 같은 에이전트가 DART 공시를 직접 찾고 **원문 본문까지 읽게** 하는 MCP 서버가 들어 있습니다. 목록 API만 감싸는 대신, 에이전트가 "무엇이 결정됐는지"를 원문에서 확인할 수 있습니다.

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

## 무엇을 하나

| 소스 | 데이터 | 수집 방식 | 키 |
|---|---|---|---|
| DART (dart.fss.or.kr) | 공시 목록·원문 | 공식 Open API | 필요(무료) |
| 연합뉴스 (yna.co.kr) | 섹션별 최신 기사(마켓+·경제·산업·전체) | 공개 RSS | 없음 |
| 네이버 검색 API (openapi.naver.com) | 키워드·종목명 뉴스 검색 | 공식 Open API | 필요(무료) |
| 토스증권 (tossinvest.com) | 대시보드·종목별 뉴스, 기사 본문 | 비공식 내부 API | **2026-10-30 무렵부터 차단** |

- **여러 출처를 한 스키마로 묶습니다.** `Disclosure`와 `NewsArticle`이 `id`·`source`·`title`·`url`·`published_at`(KST, tz 포함)을 같은 이름으로 갖습니다.
- **조용한 0건 대신 예외를 올립니다.** 토스 차단은 `TossBlockedError`, 키가 없으면 발급 방법을 담은 `NaverKeyMissingError`·`ValueError`, 잘못된 페이지 인자는 요청 전에 `ValueError`, DART 일한도 소진은 `DartQuotaExceededError`를 냅니다.
- **종목 뉴스를 검색합니다.** `NaverNewsScraper.search_news("삼성전자", tickers=["005930"])`가 최신순으로 최대 1,099건까지 넘깁니다.
- **DART 폴링과 백필을 나눕니다.** `scrape_disclosures()`는 다중 키 자동 전환과 관용적 폴링을, `search_disclosures*()`·`fetch_document()`는 엄격한 백필을 맡습니다.
- **중복을 걸러냅니다.** `Deduplicator`가 기사는 `id`, 공시는 접수번호(`rcept_no`) 기준으로 처음 본 항목만 넘깁니다.

상세 코드 예제는 [가이드](docs/guide.md#상세-사용법)와 [`examples/`](examples/)에서 볼 수 있습니다. OpenDART 직접 호출·네이버·pykrx·FinanceDataReader와 무엇이 다른지는 [다른 방법과 비교](docs/comparison.md)에 정리해 두었습니다.

## 뉴스 소스와 이용 조건

뉴스는 남의 콘텐츠라 소스마다 쓸 수 있는 범위가 다릅니다. 라이브러리는 요청만 대신하고, 아래 조건을 지키는 것은 호출하는 쪽의 몫입니다(2026-11-26 각 공식 페이지에서 확인).

- **연합뉴스 RSS**는 `robots.txt`가 `/rss/`를 허용합니다. [RSS 안내](https://www.yna.co.kr/rss/index)에 따라 **비상업적 블로그와 개인 용도로만** 쓸 수 있고, 피드에 "무단 전재-재배포, AI 학습 및 활용 금지"가 붙어 있습니다. 상업적 이용은 연합뉴스와 따로 협의해야 합니다.
- **네이버 검색 API**는 [이용약관](https://developers.naver.com/products/terms/)상 네이버 검색결과임과 원본 출처·링크를 표시해야 하고, 결과를 **저장·캐싱할 수 없으며**(서버 이력 조회용 최대 21일 예외), **AI 입력·학습에 쓰거나 제3자에게 제공할 수 없습니다.** 장기 적재나 백테스트 데이터로는 맞지 않습니다.
- **DART**는 금융감독원 공식 Open API라 공시 데이터를 저장·분석하는 용도에 씁니다. LLM 입력이나 백테스트 적재가 필요하면 DART 공시를 쓰세요.
- 네이버 금융 페이지(`finance.naver.com`)는 robots가 `Disallow: /`라 이 라이브러리가 긁지 않습니다. 구글 뉴스 RSS(`news.google.com/rss`)도 robots가 막고 있어 넣지 않았습니다.

## 예제 갤러리

아래 조각은 `async with DartScraper.from_env() as dart, YonhapScraper() as yna, NaverNewsScraper.from_env() as naver:` 안에서 실행합니다(`from datetime import date`, `from krx_news_client import DartScraper, Deduplicator, NaverNewsScraper, YonhapScraper`). 모든 조각은 [`tests/test_readme_gallery.py`](tests/test_readme_gallery.py)가 목 응답으로 매번 실행해 확인합니다.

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

## 토스 사용 시 주의

토스는 비공식 내부 API라 예고 없이 막히거나 형식이 바뀔 수 있습니다.

> **2026-10-30 무렵부터 차단:** 토스가 브라우저 세션 쿠키 없는 요청을 `400 invalid-client-state`로 거절합니다. 이 라이브러리로 매일 수집하던 곳에서 마지막 성공이 2026-10-29 17:23(KST), 첫 실패가 10-30 17:10이었고, 2026-12-06 재확인 때도 대시보드·종목별 뉴스 모두 같은 400이었습니다. `TossScraper`는 이 응답을 받으면 재시도하지 않고 `TossBlockedError`(`TossResponseError`의 하위 클래스)를 올립니다. 세션을 흉내 내 우회하지 않습니다. 뉴스는 `YonhapScraper`나 `NaverNewsScraper`로 받으세요. 토스가 다시 열리면 아래 동작이 그대로 쓰입니다.

- **코드는 6자리만 받습니다.** `A` 접두어는 자동으로 벗기며 그 외 형식은 요청 전에 `ValueError`를 냅니다.
- **페이지는 1부터, 크기는 100까지입니다.** `number=0`이나 `size=101` 이상은 요청 전에 `ValueError`를 냅니다.
- **오프셋 한계가 10,000건입니다.** `number × size`가 10,000을 넘기면 토스가 400을 주므로 대형주는 6개월에 못 미칩니다.
- **`lastPage`를 믿을 수 없습니다.** 빈 페이지가 나올 때까지 넘기고 `id`로 중복을 걷어낸 뒤 최신순으로 정렬합니다.

전체 주의사항과 응답 필드, 아키텍처는 [토스 사용 시 주의](docs/guide.md#토스-사용-시-주의)에 정리해 두었습니다.

## 설정

키는 모두 환경 변수로 넣습니다. 코드에 직접 넘기려면 `get_disclosures(..., api_key="…")`나 `DartScraper("키")`를 씁니다. 설정한 뒤에는 `krx-news doctor`로 확인합니다.

| 환경 변수 | 쓰는 곳 | 없을 때 |
|---|---|---|
| `DART_API_KEY` | 공시 목록·원문, 회사명 검색 | 발급 방법을 담은 `ValueError` |
| `DART_API_KEY_2`, `DART_API_KEY_3` | 예비 키. 일일 한도(키당 2만 건)를 다 쓰면 다음 키로 넘어갑니다 | 첫 키만 씁니다 |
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
| 스크레이퍼 클래스의 `timeout`·`max_retries` | 15초·3회 | 429·5xx만 재시도합니다. `min_delay`·`max_delay`는 요청 사이 대기(연합뉴스 0.5~1초) |

라이브러리는 디스크에 아무것도 쓰지 않습니다. DART 회사 목록만 프로세스 메모리에 하루 동안 둡니다.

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

소스에서 바로 돌려 보려면 다음처럼 합니다([uv](https://docs.astral.sh/uv/) 기준).

```bash
git clone https://github.com/younghwan91/krx-news-client.git && cd krx-news-client
uv run --extra dev pytest tests/ -q          # 테스트 (네트워크 없이 목 응답)
uv run --extra dev ruff check src tests      # 린트
uv run krx-news doctor                       # 키·네트워크 점검
uv run krx-news dart -t 삼성전자 -d 30        # 실제 DART 호출 (DART_API_KEY 필요)
```

모듈 사이 호출 흐름과 외부 API 명세는 [ARCHITECTURE.md](ARCHITECTURE.md)에 있습니다. 기여 규칙은 [CONTRIBUTING.md](CONTRIBUTING.md)를 보세요.

## 문서

| 문서 | 내용 |
|---|---|
| [가이드](docs/guide.md) | 동기 함수·DataFrame, 회사명 찾기, 연합뉴스·네이버·DART·토스 상세 사용법, 설계 배경, 응답 필드, 구조 |
| [구조](ARCHITECTURE.md) | 모듈 의존·호출 흐름, 외부 API·환경 변수·오류 모델 명세 |
| [다른 방법과 비교](docs/comparison.md) | OpenDART 직접 호출·네이버·pykrx·FinanceDataReader와 다룬 범위와 코드 비교 |
| [공시 제목 용어집](docs/glossary.md) | `keyword`·`-k`에 넣을 자주 나오는 DART 공시 제목 키워드와 영어 뜻, 정정·첨부 표시 |
| [예제](examples/) | 기본 사용법과 종목 알림 폴링 예제, 회사명으로 1년치 공시를 엑셀용 CSV로 저장하는 `filings_to_csv.py` |
| [변경 이력](CHANGELOG.md) | 버전별 변경 사항 |

## 같이 쓰면 좋은 것

| 레포 | 무엇을 하나 |
|---|---|
| [kiwoom-client](https://github.com/younghwan91/kiwoom-client) | 키움 REST API 파이썬 클라이언트. 시세·수급·호가·주문과 실시간 WebSocket, MCP 서버 |
| [krx-fundamentals-client](https://github.com/younghwan91/krx-fundamentals-client) | DART·KRX·네이버에서 기업 펀더멘탈을 모아 Pydantic 모델로 돌려주는 라이브러리 |
| [fin-checkup](https://github.com/younghwan91/fin-checkup) | 상장사 재무제표를 지표 17개 신호등으로 읽어 주는 무료 도구. 계산식·경계값 공개, 투자권유 없음 |

## 기여 및 지원

- 기여 방법(개발 환경·테스트·커밋 규칙)은 [CONTRIBUTING.md](CONTRIBUTING.md), 처음이라면 [good first issue](https://github.com/younghwan91/krx-news-client/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)부터 보세요.
- 버그 제보, 질문, 기능 제안은 [GitHub Issues](https://github.com/younghwan91/krx-news-client/issues)에 남겨 주세요.
- 만든 사람: **채영환 (Younghwan Chae)** · [GitHub @younghwan91](https://github.com/younghwan91) · [LinkedIn](https://www.linkedin.com/in/younghwan-chae/)

## 라이선스

Apache License 2.0 — 전문은 [LICENSE](LICENSE)를 참고하세요.
