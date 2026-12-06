# krx-news-client 가이드

처음 오셨다면 [README](../README.md)를 먼저 보세요.

<!-- toc -->
- [상세 사용법](#상세-사용법)
- [왜 이렇게 만들었나](#왜-이렇게-만들었나)
- [토스 사용 시 주의](#토스-사용-시-주의)
- [응답 필드](#응답-필드)
- [구조](#구조)
<!-- /toc -->

## 상세 사용법

### 동기 함수와 DataFrame

`await` 없이 한 번 부르고 끝나는 함수다. 스크립트와 Jupyter 어디서나 돈다(Jupyter처럼 이미 이벤트 루프가 도는 곳에서는 별도 스레드의 새 루프에서 돈다).

```python
from krx_news_client import find_company, get_disclosures, get_news, read_disclosure, search_news, to_dataframe

get_news(["market", "industry"], tickers=["005930"], limit=10)   # 연합뉴스, 키 없음
get_disclosures(["삼성전자", "000660"], keyword="자기주식", days=365)  # DART_API_KEY
read_disclosure("20261029800391", max_chars=4000)                 # 원문 텍스트
search_news("삼성전자", tickers=["005930"], limit=50)              # NAVER_CLIENT_ID·SECRET
find_company("현대자동차")                                         # Company(corp_code, name, stock_code, ...)

df = to_dataframe(get_disclosures(["삼성전자"], days=365))          # pip install 'krx-news-client[pandas]'
df.to_csv("삼성전자.csv", encoding="utf-8-sig")                     # 엑셀에서 한글이 깨지지 않게 BOM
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

> 2026-10-30 무렵부터(2026-11-26 처음 확인, 12-06 재확인) 토스가 세션 없는 요청을 막아 아래 호출은 `TossBlockedError`를 올린다. 뉴스는 README의 `YonhapScraper`·`NaverNewsScraper`로 받는다.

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

## 왜 이렇게 만들었나

- **서버가 아니라 라이브러리다.** 스케줄러·캐시·저장 계층이 없다. 호출한 프로세스 안에서 그때그때 매체에 요청해 정규화된 결과를 돌려주고, 저장은 호출자 몫이다([quant-airflow](https://github.com/younghwan91/quant-airflow)가 이 라이브러리로 수집해 TimescaleDB에 적재한다). [kiwoom-client](https://github.com/younghwan91/kiwoom-client)와 같은 성격이다.
- **조용한 0건보다 예외가 낫다.** 결과가 백테스트·실매매 입력이라 빈 결과가 "그날 뉴스 없음"으로 굳으면 데이터에 구멍이 난다. 종목별 뉴스 응답의 형식 변화는 `TossResponseError`(대시보드 피드는 기본 `strict=False`라 실패한 피드를 건너뛰고, `strict=True`면 예외), 잘못된 인자는 `ValueError`, DART 한도 소진은 `DartQuotaExceededError`로 올려 "공시 없음"(status=013)과 "한도 초과"(status=020)를 구분한다.
- **엄격 경로와 관용 경로를 섞지 않는다.** `search_disclosures*`는 `DartAPIError`를 그대로 올리고(백필용), `scrape_disclosures`는 오류 페이지에서 로그를 남기고 그때까지 모은 결과를 돌려준다(실시간 폴링용).
- **뉴스·공시 전용이다.** 토스의 수급·호가·AI 시그널·실시간 순위는 넣지 않는다. 수급·호가는 공식 API가 있고, 시그널·순위는 과거 시점 재현이 안 된다.
- **시각은 전부 KST, tz 포함.** 티커는 한국 종목 6자리로 통일한다.

## 토스 사용 시 주의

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
| `news_id` | 토스 기사 ID |
| `nation` | 기사 대상 시장 (`KR`/`US`) |
| `sentiment` | 토스 감성 라벨 (상세 조회 시) |
| `original_url` | 언론사 원문 URL (상세 조회 시) |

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

`BaseScraper`가 재시도(429·5xx만)·429 백오프 등 공통 처리를 맡고, 각 스크레이퍼는 매체 응답을 파싱해 정규화된 스키마로 바꾸는 일만 한다.
