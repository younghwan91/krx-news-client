# src/krx_news_client/queries.py

기준 커밋: ed3ccab

## 2. 역할

CLI(`krx-news dart`·`doc`·`watch`)와 MCP 서버(`recent_disclosures`·`read_disclosure` 도구), 동기 함수(`easy.get_disclosures`·`easy.read_disclosure`)가 같이 쓰는 DART 조회 조각이다(`src/krx_news_client/queries.py:1-5`). 같은 필터·정렬·자르기·인자 검증을 한 곳에 두어 세 진입점의 동작이 갈라지지 않게 한다. 라이브러리 사용자도 직접 import 해 쓸 수 있다.

### 이 모듈을 부르는 곳

| 호출부 | 쓰는 이름 |
|---|---|
| `src/krx_news_client/cli.py:31-40` (import) | `MARKETS`, `MAX_COMPANY_DAYS`, `MAX_DAYS`, `MAX_TICKERS_PER_COMPANY_SEARCH`, `disclosure_row`, `disclosure_text`, `recent_disclosures`, `ticker_codes` |
| `src/krx_news_client/cli.py:150` | `ticker_codes` (`_codes`: `-t` 값 → 6자리 코드, `news`·`search`·`watch` 용) |
| `src/krx_news_client/cli.py:180` | `recent_disclosures` (`dart` 명령) |
| `src/krx_news_client/cli.py:190`, `:193` | `disclosure_row` (`--json`·`--csv`) |
| `src/krx_news_client/cli.py:205` | `disclosure_text` (`doc` 명령) |
| `src/krx_news_client/cli.py:239` | `recent_disclosures(..., days=0, limit=None)` (`watch_once` 폴링) |
| `src/krx_news_client/cli.py:339-343` | `MAX_DAYS`·`MAX_TICKERS_PER_COMPANY_SEARCH`·`MAX_COMPANY_DAYS` (도움말 문구), `MARKETS` (`--market` choices) |
| `src/krx_news_client/mcp_server.py:23-29` (import) | `MAX_COMPANY_DAYS`, `MAX_DAYS`, `disclosure_row`, `disclosure_text`, `recent_disclosures` |
| `src/krx_news_client/mcp_server.py:36-37` | `MAX_COMPANY_DAYS`·`MAX_DAYS` (서버 instructions 문자열) |
| `src/krx_news_client/mcp_server.py:118`, `:127` | `recent_disclosures`, `disclosure_row` |
| `src/krx_news_client/mcp_server.py:140` | `disclosure_text` |
| `src/krx_news_client/easy.py:19` (import), `:120`, `:141` | `queries.recent_disclosures`, `queries.disclosure_text` |
| `tests/test_cli_mcp.py:15` | `disclosure_text`, `recent_disclosures`, `stock_code` |
| `tests/test_companies.py:25` | `MAX_TICKERS_PER_COMPANY_SEARCH`, `recent_disclosures` |

`stock_code` 는 src 안에서 부르는 곳이 없다(테스트 `tests/test_cli_mcp.py:139-143` 만). `_market_code` 는 이 모듈 안(`queries.py:104`)에서만 쓴다.

### 이 모듈이 import 하는 것

- `collections.abc.Sequence`, `datetime.datetime`·`timedelta` (`queries.py:9-10`)
- `krx_news_client.companies` 의 `check_ticker`·`load_companies`·`looks_like_code` (`queries.py:12`)
- `krx_news_client.models.schemas` 의 `KST`·`Disclosure` (`queries.py:13`)
- `krx_news_client.scrapers.dart.DartScraper` (`queries.py:14`) — 실제 HTTP 는 전부 이 클래스가 한다
- `krx_news_client.scrapers.toss.normalize_stock_code` (`queries.py:15`) — `A005930` → `005930`

## 3. 공개 인터페이스

### 상수

| 이름 | 종류 | 값 | 의미·의존자 |
|---|---|---|---|
| `MAX_DAYS` | `int` 상수 (`queries.py:19`) | `7` | 전체 시장 검색(종목 없음 또는 11개 이상)의 `days` 상한. CLI 도움말(`cli.py:340`), MCP instructions(`mcp_server.py:37`)가 읽는다. `easy.py:110`·`mcp_server.py:109-110` 의 docstring 에는 숫자 7 이 하드코딩돼 있어 값을 바꾸면 같이 고쳐야 한다 |
| `MAX_TICKERS_PER_COMPANY_SEARCH` | `int` 상수 (`queries.py:24`) | `10` | 종목이 1~10개면 회사별(`corp_code`) 검색, 그 이상이면 전체 시장 스캔 후 필터. CLI 도움말(`cli.py:341`), 테스트(`tests/test_companies.py:175`) |
| `MAX_COMPANY_DAYS` | `int` 상수 (`queries.py:27`) | `3660` | 회사별 검색의 `days` 상한(약 10년). CLI(`cli.py:342`), MCP instructions(`mcp_server.py:36`). `easy.py:111`·`mcp_server.py:109` docstring 에 3660 이 하드코딩돼 있다 |
| `MARKETS` | `dict[str, str]` (`queries.py:34`) | `{"kospi": "Y", "kosdaq": "K", "konex": "N", "etc": "E"}` | 시장 이름 → DART `corp_cls` 코드. CLI `--market` choices(`cli.py:343`) |
| `_NAMES_NEED_KEY` | `str` (비공개, `queries.py:29-32`) | 안내 문구 | `ticker_codes` 가 이름을 받았는데 `dart is None` 일 때의 `ValueError` 메시지. 테스트(`tests/test_companies.py:209-213`)가 메시지 안의 `DART_API_KEY`·`005930` 을 확인한다 |

### 함수

| 이름 | 종류 | 시그니처 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| `stock_code` | 동기 함수 (`queries.py:37-42`) | `stock_code(code: str) -> str` | 6자리 코드 | `ValueError` (6자 영숫자가 아님) | `A` 접두를 벗긴다. 영숫자 판정이 `str.isalnum()` 이라 한글·영문 6자도 통과한다(7절 L-5) |
| `_market_code` | 동기, 비공개 (`queries.py:45-51`) | `_market_code(market: str \| None) -> str \| None` | `"Y"`·`"K"`·`"N"`·`"E"` 또는 `None` | `ValueError` (모르는 시장) | 이름(대소문자 무시) 또는 DART 코드(대소문자 무시) 둘 다 받는다 |
| `ticker_codes` | `async` (`queries.py:54-66`) | `ticker_codes(values: Sequence[str], dart: DartScraper \| None) -> list[str]` | 6자리 코드 목록(입력 순서, 중복 제거) | `ValueError` (형식 오류·이름인데 `dart is None`·이름 풀이 실패·코드가 DART 목록에 없음[이름과 섞였을 때]) | 코드만이면 HTTP 요청이 없다 |
| `recent_disclosures` | `async` (`queries.py:69-131`) | `recent_disclosures(dart, *, tickers=None, keyword=None, days=1, market=None, include_corrections=False, limit=50) -> list[Disclosure]` | 접수번호 역순 `Disclosure` 목록 | `ValueError` (인자 검증, 이름 풀이), `DartAPIError`·`DartQuotaExceededError` (회사 목록 다운로드 시), `DartQuotaExceededError` (목록 조회 한도) | 목록 조회 자체는 관용 경로(`scrape_disclosures`)라 그 밖의 오류는 로그 후 부분 결과(7절 H-1) |
| `disclosure_text` | `async` (`queries.py:134-150`) | `disclosure_text(dart, rcept_no: str, *, max_chars: int = 8000) -> str` | 파일별 `## 파일명` 머리를 붙여 이은 텍스트, `max_chars` 초과분은 잘라 안내문을 붙인다 | `ValueError` (형식·`max_chars < 1`·문서 없음), `DartAPIError`, `DartQuotaExceededError`, httpx 예외 | 엄격 경로 |
| `disclosure_row` | 동기 함수 (`queries.py:153-164`) | `disclosure_row(d: Disclosure) -> dict[str, str \| bool]` | 키 8개의 납작한 dict | 없음 | CLI `DISCLOSURE_FIELDS`(`cli.py:112-113`)와 키 순서가 같다 |

`disclosure_row` 의 키: `rcept_no`, `date`(접수일 ISO 문자열), `company`, `ticker`, `title`(공백 덩어리 접음), `market`(`corp_cls` 원문 코드 `Y`/`K`/`N`/`E`, 이름으로 되돌리지 않는다), `is_correction`, `url` (`queries.py:155-164`).

## 4. 데이터 흐름

### 4.1 `recent_disclosures` — 경로 선택

```mermaid
flowchart TD
    A[tickers, keyword, days, market, include_corrections, limit] --> B["checked = check_ticker(t) 각각 (93)<br/>형식 오류면 요청 전 ValueError"]
    B --> C{"len(checked) 가 1~10 ? (94)"}
    C -- 예: per_company --> D["max_days = 3660 (95)"]
    C -- 아니오: 전체 시장 --> E["max_days = 7 (95)"]
    D --> F{"days 가 0~max_days ? (96-101)"}
    E --> F
    F -- 아니오 --> X1[ValueError]
    F -- 예 --> G{"limit 이 None 또는 1 이상 ? (102-103)"}
    G -- 아니오 --> X2[ValueError]
    G -- 예 --> H["corp_cls = _market_code(market) (104)<br/>today = now(KST), bgn/end = YYYYMMDD (105-107)"]
    H --> I{"per_company ? (108)"}
    I -- 예 --> J["load_companies(dart) (109)<br/>캐시 없으면 corpCode.xml 다운로드"]
    J --> K["companies = resolve(t) 중복 제거 (110)<br/>codes = stock_code 집합 (111)"]
    K --> L["회사마다 scrape_disclosures(corp_code=...) (113-116)<br/>rcept_no 로 setdefault (117)"]
    I -- 아니오 --> M["codes = set(ticker_codes(checked, dart)) (120)"]
    M --> N["scrape_disclosures(bgn, end, corp_cls) 전체 시장 (121)"]
    L --> P["필터: ticker ∈ codes, keyword ⊂ title, 정정 제외 (122-128)"]
    N --> P
    P --> Q["rcept_no 내림차순 정렬 (130)"]
    Q --> R["limit 자르기 (131)"]
```

- **종목 입력 → 경로.** `tickers` 를 `check_ticker` 로 먼저 다듬는다(`queries.py:93`). 형식이 틀린 값(숫자만인데 6자리가 아님, 빈 문자열)은 여기서 `ValueError` 가 나고 HTTP 요청은 없다(`tests/test_cli_mcp.py:103-111` 의 `{"tickers": ["5930"]}`). 다듬은 개수가 1~10이면 회사별, 0 이거나 11 이상이면 전체 시장이다(`queries.py:94`). 개수는 **중복 제거 전** 값으로 센다 — 같은 코드를 11번 주면 전체 시장 경로가 된다.
- **기간 검증.** 회사별은 0~3660, 전체 시장은 0~7 (`queries.py:95-101`). 오류 메시지에 어느 범위인지와, 전체 시장일 때 "10개 이하로 주면 더 길게" 안내가 들어간다(`queries.py:97-100`).
- **날짜 계산(KST).** `today = datetime.now(tz=KST)` (`queries.py:105`), `bgn_de = (today - timedelta(days=days))` 의 `YYYYMMDD` (`queries.py:106`), `end_de = today` 의 `YYYYMMDD` (`queries.py:107`). 벽시계가 KST 라 UTC 00:00~09:00 사이에도 KST 날짜가 나온다. `days=0` 이면 `bgn_de == end_de` (오늘만, `tests/test_cli_mcp.py:95-100`), `days=1` 이면 어제·오늘(`scrape_disclosures` 기본값 `dart.py:402-405` 과 같다).
- **회사별 경로**(`queries.py:108-118`).
  1. `load_companies(dart)` 로 DART 회사 목록(`corpCode.xml`, zip 약 3.6MB)을 받거나 프로세스 캐시에서 꺼낸다(`companies.py:114-121`). 코드만 줬어도 `corp_code` 를 알아야 하므로 목록이 필요하다.
  2. `directory.resolve(t)` 로 각 입력을 `Company` 로 푼다. 이름은 DART 정식 이름과 같아야 하고, 코드가 목록에 없으면(ETF 등) `ValueError` (`companies.py:80-101`). `dict.fromkeys` 로 같은 회사를 한 번만 남긴다(`queries.py:110`; `Company` 는 frozen 이라 해시 가능, `schemas.py:102`).
  3. 회사마다 `dart.scrape_disclosures(bgn_de, end_de, corp_cls, corp_code=company.corp_code)` 를 순서대로 `await` 한다(`queries.py:113-116`). 엔드포인트는 `GET https://opendart.fss.or.kr/api/list.json` (`dart.py:228`), 페이지당 100건(`dart.py:199`), `total_page` 까지 넘긴다(`dart.py:409-426`). `corp_code` 를 주면 DART 의 3개월 기간 제한이 없다(`dart.py:224-226`).
  4. 결과는 `rcept_no` 를 키로 `setdefault` 해 회사 간·페이지 간 중복을 없앤다(`queries.py:112`, `:117`).
- **전체 시장 경로**(`queries.py:119-121`).
  1. `ticker_codes(checked, dart)` 로 필터용 코드 집합을 만든다(`queries.py:120`). 종목이 없으면 빈 집합(필터 없음), 코드만이면 HTTP 없이 정규화만, 이름이 섞이면 회사 목록을 받아 푼다.
  2. `dart.scrape_disclosures(bgn_de, end_de, corp_cls)` 한 번(`queries.py:121`) — 내부에서 모든 페이지를 넘긴다. 하루 5~15페이지라 7일이면 수십~백여 호출이다(`queries.py:17-18`, `:21-23` 주석).
  3. 이 경로에는 `rcept_no` 중복 제거가 **없다**(7절 M-1).
- **필터**(`queries.py:122-128`). 세 조건을 AND 로 건다.
  - `not codes or d.ticker in codes` — 코드 집합이 비면 전 종목.
  - `not keyword or keyword in d.title` — 대소문자·공백을 그대로 비교하는 부분 문자열 검사. `d.title` 은 `report_nm.strip()` (`dart.py:443`)이라 앞뒤 공백은 없지만 안쪽의 긴 공백 덩어리는 남아 있다.
  - `include_corrections or not d.is_correction` — 기본은 제목이 `[기재정정]`·`[첨부정정]`·`[첨부추가]`·`[정정]` 으로 **시작하는** 공시를 뺀다(`schemas.py:12`, `:25-32`, `dart.py:456`).
- **정렬·자르기**(`queries.py:129-131`). `rcept_no` 문자열 내림차순. `rcept_dt` 에 시각이 없어 같은 날 안의 순서는 접수번호로 정한다는 전제다(`queries.py:129` 주석). 그다음 `limit` 이 `None` 이면 전부, 아니면 앞에서 `limit` 건.
- **시각.** 반환되는 `Disclosure.published_at` 은 `rcept_dt` 의 00:00 KST, tz-aware 다(`dart.py:435-438`). 날짜 파싱이 실패하면 수집 시각(`datetime.now(tz=KST)`)으로 대체된다(`dart.py:439-440`).

### 4.2 `ticker_codes`

```mermaid
flowchart LR
    V[values] --> C["check_ticker 각각 (60)"]
    C --> D{"모두 looks_like_code ? (61)"}
    D -- 예 --> R1["dict.fromkeys(checked) (62)<br/>HTTP 없음"]
    D -- 아니오 --> E{"dart is None ? (63)"}
    E -- 예 --> X["ValueError(_NAMES_NEED_KEY) (64)"]
    E -- 아니오 --> F["load_companies(dart) (65)"]
    F --> G["resolve(v).stock_code 각각, 중복 제거 (66)<br/>코드도 목록에서 찾는다"]
```

빈 `values` 는 `all([]) == True` 라 `[]` 를 돌려준다(`queries.py:61-62`). 이름이 하나라도 섞이면 **코드까지** `directory.resolve` 를 거치므로 DART 목록에 없는 코드(ETF·ETN)가 그때만 오류가 된다(7절 L-3).

### 4.3 `disclosure_text`

1. `rcept_no` 가 `isdigit()` 이고 14자인지 확인, 아니면 `ValueError` (`queries.py:139-140`). 요청 전이다(`tests/test_cli_mcp.py:131-136`).
2. `max_chars < 1` 이면 `ValueError` (`queries.py:141-142`).
3. `dart.fetch_document(rcept_no)` (`queries.py:143`) → `GET https://opendart.fss.or.kr/api/document.xml?rcept_no=…` (`dart.py:344-346`). 성공이면 zip, 각 파일을 `DisclosureDocument` 로 푼다(`dart.py:349-365`). DART 상태 013(없음)은 빈 리스트(`dart.py:330-331`, `:347`), 020 은 다음 키, 그 밖(예: 014 "파일이 존재하지 않습니다")은 `DartAPIError` (`dart.py:332-333`).
4. 빈 리스트면 `ValueError("DART has no document …")` (`queries.py:144-145`) — 빈 문자열을 "본문 없음"으로 오해하지 않게 한다.
5. 파일마다 `## {filename}\n\n{text}` 를 만들어 빈 줄 두 개로 잇는다(`queries.py:146`).
6. 길이가 `max_chars` 를 넘으면 앞 `max_chars` 자 + `\n\n[... {생략 글자 수:,}자 생략 -- max_chars 를 늘려 더 읽기]` (`queries.py:147-149`). 그래서 반환 길이는 `max_chars` 보다 안내문만큼 길다.

### 4.4 `disclosure_row`

`Disclosure` → dict. `date` 는 `d.published_at.date().isoformat()` (`queries.py:157`) — `published_at` 이 지닌 tz 의 날짜다. 라이브러리가 만든 값은 KST 00:00 이라 접수일과 같지만, 다른 tz 로 바뀐 값이 들어오면 날짜가 달라진다(7절 L-2). `title` 은 `" ".join(d.title.split())` 로 공백 덩어리를 한 칸으로 접는다(`queries.py:160`).

## 5. 함수·클래스별 상세

### 모듈 상수 (`queries.py:17-34`)

- `MAX_DAYS = 7` (`:19`), `MAX_TICKERS_PER_COMPANY_SEARCH = 10` (`:24`), `MAX_COMPANY_DAYS = 3660` (`:27`), `_NAMES_NEED_KEY` (`:29-32`), `MARKETS` (`:34`). 모두 import 시 한 번 만들어지는 불변 값처럼 쓰인다(`MARKETS` 는 dict 라 바깥에서 바꿀 수는 있지만 바꾸는 코드는 없다).

### `stock_code(code)` — `queries.py:37-42`

- `normalize_stock_code(code)` 로 `str(code or "").strip()` 후, 7자이면서 `A` 로 시작하면 앞 글자를 벗긴다(`toss.py:129-138`).
- `len == 6 and isalnum()` 이 아니면 `ValueError(f"ticker must be a 6-character KRX code like 005930, got {code!r}")` (`queries.py:40-41`).
- 경계: `"A005930"` → `"005930"`, `"0193K0"` → 그대로, `"AAPL"` → 오류(`tests/test_cli_mcp.py:139-143`). `None` → `""` → 오류. `"SIMPAC"`·`"삼성전자우선"`처럼 숫자로 시작하지 않는 6자 영숫자(한글 포함)도 통과한다 — `companies.looks_like_code` 와 기준이 다르다(7절 L-5).
- 부작용 없음.

### `_market_code(market)` — `queries.py:45-51`

- `market` 이 falsy(`None`, `""`)면 `None` (전 시장, `corp_cls` 파라미터 생략) (`:46-47`).
- `MARKETS.get(market.lower(), market.upper())` — 이름이면 코드로, 아니면 대문자로 바꾼 입력을 코드 후보로 쓴다(`:48`). 그래서 `"kospi"`·`"KOSPI"`·`"Y"`·`"y"` 가 모두 `"Y"` 다.
- 후보가 `MARKETS.values()` 에 없으면 `ValueError(f"unknown market {market!r}; choose from {sorted(MARKETS)}")` (`:49-50`). 테스트: `{"market": "nasdaq"}` (`tests/test_cli_mcp.py:105`).
- `market` 이 `str` 이 아니면(예: 정수) `.lower()` 에서 `AttributeError` — 타입 힌트 밖 입력이다.

### `ticker_codes(values, dart)` — `queries.py:54-66`

- `checked = [check_ticker(v) for v in values]` (`:60`). 각 값은 코드면 6자리로, 이름이면 앞뒤 공백을 뗀 문자열로(`companies.py:46-59`).
- 모두 코드 꼴이면 `list(dict.fromkeys(checked))` (`:61-62`) — 입력 순서를 지키고 중복을 뺀다. HTTP 요청 없음(`tests/test_companies.py:182`).
- 이름이 섞였는데 `dart is None` 이면 `ValueError(_NAMES_NEED_KEY)` (`:63-64`). CLI 는 `DART_API_KEY` 가 없을 때 `dart=None` 을 넘겨 이 메시지를 한 줄 오류(종료 코드 2)로 보인다(`cli.py:148`, `:403-405`; `tests/test_companies.py:209-213`).
- 그 밖이면 `load_companies(dart)` 후 `directory.resolve(v).stock_code` 를 중복 제거해 돌려준다(`:65-66`). `resolve` 의 `ValueError`(이름 없음, 동명 동률, 목록에 없는 코드)가 그대로 올라간다. `load_companies` 의 `DartAPIError`·`DartQuotaExceededError`·httpx 예외도 그대로다.
- `values` 가 `str` 이면 글자 단위로 돈다(호출부 책임 — `easy.py.md` 7절 M-2 참고).
- 부작용: 회사 목록 캐시를 채울 수 있다(`companies.py:120`).

### `recent_disclosures(dart, *, tickers, keyword, days, market, include_corrections, limit)` — `queries.py:69-131`

단계별(4.1 그림과 같다).

1. `checked` 계산(`:93`). `tickers` 가 `None`·빈 리스트면 `[]`.
2. `per_company` 판정(`:94`). 경계: 정확히 10개면 회사별, 11개면 전체 시장(`tests/test_companies.py:174-182` 가 11개를 확인).
3. `max_days` 선택과 `days` 범위 검사(`:95-101`). 경계: `days=0` 허용, `days=7`(전체 시장)·`days=3660`(회사별) 허용, `days=8`·`-1` 거부(`tests/test_cli_mcp.py:105`), 전체 시장 `days=30` 거부(`tests/test_companies.py:168-171`). `bool` 은 `int` 의 하위형이라 `True` 가 1일로 통과한다.
4. `limit` 검사(`:102-103`). `None` 허용, `0`·음수 거부(`tests/test_cli_mcp.py:105` 의 `{"limit": 0}`).
5. `corp_cls = _market_code(market)` (`:104`).
6. KST 날짜 계산(`:105-107`).
7. 회사별 분기(`:108-118`). 순차 `await` 라 회사 수만큼 직렬 호출이다. 회사 하나의 기간 전체를 다 넘긴 뒤에 `limit` 으로 자르므로, `days=3660` 이면 대형주는 수십 페이지를 다 받는다(예: 삼성전자 10년 5,621건 → 57페이지, CHANGELOG 2026-12-06 확인 수치). `codes` 는 풀린 회사의 `stock_code` 집합(`:111`)이고, 아래 필터에서 다시 걸린다 — `corp_code` 로 이미 좁혔으므로 사실상 중복 조건이다.
8. 전체 시장 분기(`:119-121`).
9. 필터(`:122-128`), 정렬(`:130`), 자르기(`:131`).

예외·부작용:
- 인자 검증 `ValueError` 는 모두 HTTP 이전이다. 단 회사별 경로의 이름 풀이 실패는 회사 목록 다운로드 **후**, 목록 조회(`list.json`) **전**이다(`tests/test_companies.py:185-189`).
- `scrape_disclosures` 는 `DartQuotaExceededError` 만 올리고, 그 밖의 예외(`DartAPIError`, httpx `HTTPStatusError`·`RequestError`, JSON 오류)는 `logger.exception` 으로 남긴 뒤 그때까지 모은 행만 돌려준다(`dart.py:410-421`). 이 함수는 그것을 그대로 받아 쓰므로 일부 페이지·일부 회사가 빠진 결과가 오류 없이 나올 수 있다(7절 H-1).
- 상태: 회사 목록 캐시(`companies._cache`)를 채운다. `dart` 의 키 커서(`dart.py:184-187`)가 호출마다 돈다.

### `disclosure_text(dart, rcept_no, *, max_chars)` — `queries.py:134-150`

- 검증 두 단계(`:139-142`), 다운로드(`:143`), 빈 결과 오류(`:144-145`), 조립(`:146`), 자르기(`:147-149`).
- 경계: `max_chars=1` 허용. 정확히 `max_chars` 자면 자르지 않는다(`len(text) > max_chars` 조건, `:147`). 안내문의 생략 수는 천 단위 쉼표(`{omitted:,}`).
- `rcept_no` 가 `None` 이면 `.isdigit()` 에서 `AttributeError`(타입 힌트 밖). `isdigit()` 은 전각 숫자(`２０２６…`)도 참이라 그런 입력은 검증을 지나 DART 까지 간다(7절 Nit).
- 부작용 없음(키 커서만 돈다).

### `disclosure_row(d)` — `queries.py:153-164`

- 순수 함수. 4.4 참고. `d.title` 이 빈 문자열이면 `""`.

## 6. 오류·예외 모델

| 경로 | 언제 | 호출부가 보는 것 |
|---|---|---|
| `check_ticker` → `ValueError` (`companies.py:54-58`) | 숫자만인데 6자리가 아님, 빈 값 | `recent_disclosures`·`ticker_codes` 에서 요청 전에 올라간다. CLI 종료 코드 2 + 한 줄(`cli.py:403-405`), MCP 는 `ToolError(str(e))` (`mcp_server.py:87-88`), easy 는 그대로 |
| `days` 범위 `ValueError` (`queries.py:96-101`) | 범위 밖 | 위와 같다 |
| `limit` `ValueError` (`queries.py:102-103`) | `limit < 1` | 위와 같다 |
| `_market_code` `ValueError` (`queries.py:49-50`) | 모르는 시장 | 위와 같다. CLI 는 argparse `choices` 가 먼저 막는다(`cli.py:343`) |
| `_NAMES_NEED_KEY` `ValueError` (`queries.py:63-64`) | 이름을 줬는데 `dart is None` | CLI `news`/`search`/`watch` 에서만 생긴다(`dart`·MCP·easy 는 항상 스크레이퍼를 넘긴다) |
| `resolve` `ValueError` (`companies.py:89-100`) | 없는 이름(가까운 이름 제안), 동명 동률, 목록에 없는 코드 | 메시지에 후보가 담긴다. MCP 는 모델이 고쳐 부르도록 그대로 전달(`tests/test_cli_mcp.py:267-276`) |
| `load_companies` → `DartAPIError`·`DartQuotaExceededError` (`dart.py:305-308`, `:310-336`) | 회사 목록 다운로드 실패 | 엄격 — 그대로 올라간다. CLI 종료 코드 1(`cli.py:406-409`) |
| `scrape_disclosures` 의 `DartQuotaExceededError` (`dart.py:415-416`) | 모든 키 한도 소진 | 그대로 올라간다 |
| `scrape_disclosures` 의 그 밖 오류 (`dart.py:417-421`) | 잘못된 키(010), 일시 네트워크 오류, 5xx 재시도 소진 등 | **삼켜진다.** 로그(ERROR, 키는 마스킹)만 남고 부분/빈 결과가 정상처럼 돌아온다 |
| `disclosure_text` `ValueError` (`queries.py:139-145`) | 형식, `max_chars`, 문서 없음(013) | 위와 같다 |
| `fetch_document` `DartAPIError` (`dart.py:332-333`) | 014 등 | CLI 종료 코드 1(`tests/test_cli_mcp.py:195-201`) |

## 7. 리뷰 소견

### H-1 (High) — 일회성 조회가 관용 경로를 써서 조용한 0건·부분 결과가 나온다

- 위치: `src/krx_news_client/queries.py:114-116`, `src/krx_news_client/queries.py:121` (→ `src/krx_news_client/scrapers/dart.py:410-421`)
- 문제: `recent_disclosures` 는 CLI `dart`, MCP `recent_disclosures`, `easy.get_disclosures` 의 일회성 조회와 `watch` 폴링이 같이 쓰는데, 목록 조회를 관용 경로인 `scrape_disclosures` 로 한다. 이 메서드는 한도 초과만 올리고 나머지 예외는 로그 후 `break` 한다. CLAUDE.md 의 "조용한 0건보다 예외" 방침과 어긋난다. 관용 동작은 폴링용으로 의도된 것이지만(`dart.py:388-394`), 이 함수는 백필·에이전트 답변·`get_disclosures(days=3660)` 같은 엄격해야 할 호출에도 쓰인다.
- 실패 시나리오:
  1. `DART_API_KEY` 가 틀린 키(DART 상태 `010`)인 상태에서 `krx-news dart --keyword 유상증자` (종목 없음 → 전체 시장 경로). `search_disclosures` 가 `DartAPIError` 를 올리고 `scrape_disclosures` 가 잡아 `[]` → CLI 는 "조건에 맞는 공시가 없습니다."를 찍고 종료 코드 0. (로깅을 설정하지 않았으면 파이썬의 `logging.lastResort` 가 ERROR 트레이스백을 stderr 에 찍기는 하지만, 반환값·종료 코드·`--json` 출력은 "0건"이다.) MCP 는 에이전트에게 빈 목록을 돌려줘 "공시가 없다"고 답하게 한다. CLI 의 `except (DartAPIError, …)` (`cli.py:406`)는 이 경로에서 절대 걸리지 않는다. (회사별 경로는 앞선 `load_companies` 가 엄격해 같은 키 오류가 드러난다.)
  2. `get_disclosures(["삼성전자"], days=3660)` 도중 30페이지에서 일시적 `ConnectError`(재시도 3회 소진) → 1~29페이지만 담긴 리스트가 정상처럼 반환되어 백테스트 입력에 조용한 결측이 생긴다.
- 제안: 이 함수는 엄격 경로로 바꾸고, 폴링(`cli.watch_once`)만 관용이 필요하면 거기서 잡는다. 예를 들어 `DartScraper` 에 엄격 페이징 + 행 변환 메서드를 두거나 `scrape_disclosures` 에 `strict` 인자를 더한다.

```python
# before (queries.py:114-116)
for d in await dart.scrape_disclosures(
    bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls, corp_code=company.corp_code
):
# after
for d in await dart.scrape_disclosures(
    bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls, corp_code=company.corp_code,
    strict=True,  # dart.py: except Exception: if strict: raise
):
```

- 확신도: CONFIRMED (`queries.py:121` → `dart.py:411-421` 경로를 따라갔다. 테스트 `tests/test_scrapers.py:331-358` 이 `scrape_disclosures` 의 부분 결과 동작을 고정하고 있다).

### M-1 (Medium) — 전체 시장 경로에 접수번호 중복 제거가 없다

- 위치: `src/krx_news_client/queries.py:121` (회사별 경로 `:112`, `:117` 에는 있다)
- 문제: 회사별 경로는 `by_no.setdefault(d.rcept_no, d)` 로 중복을 없애지만 전체 시장 경로는 `scrape_disclosures` 결과를 그대로 쓴다. DART `list.json` 은 기본이 최신순(desc)이라, 페이지를 넘기는 사이 새 공시가 접수되면 앞 페이지 마지막 행이 다음 페이지 첫 행으로 밀려 두 번 온다.
- 실패 시나리오: 장중에 `get_disclosures(days=7)`(전체 시장, 약 50~100페이지, 수십 초) 실행 중 공시 3건이 새로 접수 → 페이지 경계마다 밀린 행이 중복 → 반환 리스트에 같은 `rcept_no` 가 두 번 들어가고, `limit` 안의 다른 공시를 밀어낸다. CLAUDE.md 가 "중복이 틀리면 안 된다"고 적은 출력이다.
- 제안: 두 경로 공통으로 접수번호 중복 제거.

```python
# before (queries.py:121)
items = await dart.scrape_disclosures(bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls)
# after
rows = await dart.scrape_disclosures(bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls)
items = list({d.rcept_no: d for d in reversed(rows)}.values())  # 또는 setdefault 루프
```

- 확신도: PLAUSIBLE (코드에 중복 제거가 없는 것은 CONFIRMED, DART 페이지 밀림은 최신순 정렬에서 나오는 추론이다).

### L-1 (Low) — 회사별 장기간 조회가 `limit` 과 무관하게 모든 페이지를 받는다

- 위치: `src/krx_news_client/queries.py:113-118`, `:131`
- 문제: `limit=30` 이라도 `days=3660` 이면 회사별로 전 기간을 다 받은 뒤 자른다.
- 실패 시나리오: MCP 에이전트가 `recent_disclosures(ticker="삼성전자", days=3660)`(기본 `limit=30`)를 부르면 약 57번 `list.json` 을 호출한다(키 일한도 20,000건의 일부를 소모, 수십 초 지연). 결과는 맞다.
- 제안: 필터가 없을 때(키워드 없음, 정정 포함)는 DART 가 최신순이므로 `limit` 건이 차면 멈출 수 있다. 필터가 있으면 지금처럼 전부 받아야 한다. 적어도 docstring 에 비용을 적는다.
- 확신도: CONFIRMED (비용), 최적화의 안전성은 DART 정렬 전제에 의존한다.

### L-2 (Low) — `disclosure_row` 의 `date` 가 KST 로 바꾸지 않은 날짜다

- 위치: `src/krx_news_client/queries.py:157`
- 문제: docstring 은 "날짜는 접수일(KST)"이라 하지만 `published_at.date()` 는 값이 지닌 tz 기준이다.
- 실패 시나리오: 소비자가 TimescaleDB(`timestamptz`, 세션 TZ=UTC)에서 읽은 `Disclosure`(published_at = `2026-11-25 15:00+00:00`, 즉 11-26 00:00 KST)를 `disclosure_row` 에 넣으면 `date` 가 `"2026-11-25"` 로 하루 이르다.
- 제안:

```python
# before
"date": d.published_at.date().isoformat(),
# after
"date": d.published_at.astimezone(KST).date().isoformat(),
```

  (naive 값이면 `astimezone` 이 로컬 tz 로 해석하므로, naive 를 막는 것은 `schemas.py` 쪽 소견 참고. 같은 문제가 `cli.py:100` 의 `_disclosure_line` 에도 있다.)
- 확신도: CONFIRMED (라이브러리가 만든 값은 KST 라 지금 경로에서는 맞다 — 외부 입력 시나리오).

### L-3 (Low) — 이름이 섞이면 코드까지 DART 목록에서 찾아 ETF 코드가 실패한다

- 위치: `src/krx_news_client/queries.py:66`
- 문제: 코드만일 때는 목록 없이 통과시키지만(`:61-62`), 이름이 하나라도 섞이면 모든 값을 `directory.resolve` 에 넣는다. DART 목록에 없는 코드(ETF·ETN)는 그때만 `ValueError` 다.
- 실패 시나리오: `krx-news news -t 069500 삼성전자` → `069500 is not in DART's company list` 로 종료 코드 2. `-t 069500` 만 주면 정상 동작한다. 연합뉴스 기사 필터는 ETF 코드도 의미가 있다.
- 제안:

```python
# before
return list(dict.fromkeys(directory.resolve(v).stock_code for v in checked))
# after
return list(dict.fromkeys(
    v if looks_like_code(v) else directory.resolve(v).stock_code for v in checked
))
```

- 확신도: CONFIRMED.

### L-4 (Low) — 같은 날 공시 순서를 접수번호로 정하는 전제

- 위치: `src/krx_news_client/queries.py:129-130`
- 문제: 주석은 "같은 날끼리는 접수번호가 곧 접수 순서"라고 하지만, DART 접수번호 9번째 자리가 `8` 인 번호(예: `20260915800820`, `tests/test_dart_extras.py:84`)는 거래소 공시 계열로 알려져 있어 `00xxxx` 계열과 시간 순서가 섞일 수 있다. 결과 순서는 "최신 접수 순"과 다를 수 있다.
- 실패 시나리오: 같은 날 오전 거래소 공시 `…800001` 과 오후 금감원 공시 `…000500` 이 있으면 오전 것이 앞에 온다. `limit` 경계에서 오후 공시가 잘릴 수 있다.
- 제안: 정렬 키는 그대로 두더라도 주석·docstring 을 "접수번호 내림차순"으로 정확히 적는다.
- 확신도: PLAUSIBLE (DART 번호 체계에 대한 외부 지식, 코드로 검증하지 않았다).

### L-5 (Low) — `stock_code` 가 `looks_like_code` 와 다른 기준을 쓴다

- 위치: `src/krx_news_client/queries.py:40`
- 문제: `isalnum()` 은 한글·영문도 참이고, 첫 글자가 숫자인지 보지 않는다.
- 실패 시나리오: `stock_code("SIMPAC")` → `"SIMPAC"`, `stock_code("삼성전자우선")` → 그대로. 공개 헬퍼라 소비자가 검증용으로 쓰면 회사명을 코드로 통과시킨다.
- 제안:

```python
# before
if not (len(normalized) == 6 and normalized.isalnum()):
# after
if not looks_like_code(normalized):
```

- 확신도: CONFIRMED (`str.isalnum` 은 한글 음절에 참이다).

### Nit

- `src/krx_news_client/queries.py:126` — `keyword in d.title` 은 원 제목의 공백 덩어리(`"주요사항보고서(유상증자결정)   (정정)"`, `tests/test_cli_mcp.py:36`)를 그대로 비교한다. 출력은 `disclosure_row` 가 공백을 접어 보여 주므로(`:160`), 화면에 보인 그대로 `"유상증자결정) (정정)"` 을 키워드로 넣으면 매칭되지 않는다. 비교 전에 `" ".join(d.title.split())` 로 접으면 일관된다. CONFIRMED.
- `src/krx_news_client/queries.py:94` — 회사별/전체 시장 판정이 중복 제거 전 개수다. 같은 코드를 11번 주면 전체 시장(최대 7일)이 된다. `len(dict.fromkeys(checked))` 로 세면 된다. CONFIRMED.
- `src/krx_news_client/queries.py:125` — 회사별 경로에서 `d.ticker in codes` 는 `corp_code` 로 이미 좁힌 결과에 다시 거는 조건이다. 회사 목록 캐시(최대 24시간)와 `list.json` 의 `stock_code` 가 어긋나면(코드 변경 직후) 그 회사 공시가 조용히 빠진다. 회사별 경로에서는 필터를 생략해도 된다. PLAUSIBLE.
- `src/krx_news_client/queries.py:139` — `isdigit()` 은 전각 숫자도 참이다. `rcept_no.isascii() and rcept_no.isdigit()` 가 더 정확하다. CONFIRMED.

### 확인했고 문제없는 것

- KST 날짜 경계: `today` 는 `datetime.now(tz=KST)` 한 번으로 시작·끝을 같이 만든다(`:105-107`). UTC 기준 날짜 오류(`dart.py:400-401` 주석이 경고하는 것)가 없다. `days=0` 은 오늘만.
- 인자 검증이 HTTP 이전에 끝난다(`tests/test_cli_mcp.py:103-111` 이 요청 0건을 확인).
- 회사별 경로의 회사 중복 제거(`:110`)와 접수번호 중복 제거(`:117`).
- `disclosure_text` 가 013 을 빈 문자열이 아니라 `ValueError` 로 바꾼다(`:144-145`).
- `corp_code` 검색에 3개월 제한이 없다는 전제는 `dart.py:225` 에 2026-12-06 실측으로 기록돼 있다.
- 회사 목록 캐시를 쓰는 것은 의도된 설계다(CLAUDE.md, `companies.py:11`).

## 8. 테스트 커버리지

| 동작 | 테스트 |
|---|---|
| 키워드 필터, 정정 기본 제외, 접수번호 역순, `A` 접두 코드 | `tests/test_cli_mcp.py::test_recent_disclosures_filters_and_sorts` |
| `market="kosdaq"` → `corp_cls=K`, `days=0` → `bgn_de == end_de` | `tests/test_cli_mcp.py::test_recent_disclosures_sends_market_code` |
| `days=8`·`-1`, `limit=0`, `market="nasdaq"`, `tickers=["5930"]` 를 요청 전에 거부 | `tests/test_cli_mcp.py::test_recent_disclosures_rejects_bad_arguments_before_request` |
| 이름 → `corp_code` 로 회사별 검색 | `tests/test_companies.py::test_recent_disclosures_by_name_searches_that_company`, `tests/test_cli_mcp.py::test_mcp_recent_by_company_name_over_a_year` |
| 전체 시장 `days=30` 거부 | `tests/test_companies.py::test_recent_disclosures_whole_market_still_capped` |
| 11개 종목 → 전체 시장, 코드만이면 회사 목록 요청 없음, `days=30` 거부 | `tests/test_companies.py::test_many_tickers_scan_the_market_instead` |
| 모르는 이름이 `list.json` 전에 실패 | `tests/test_companies.py::test_unknown_name_fails_before_listing` |
| `ticker_codes` 이름 + `dart=None` → 안내 오류 | `tests/test_companies.py::test_cli_news_name_without_key_explains` |
| `ticker_codes` 형식 오류 → 한 줄 오류 | `tests/test_cli_mcp.py::test_cli_bad_ticker_is_one_line_error` |
| `disclosure_text` 자르기·013·형식 오류 | `tests/test_cli_mcp.py::test_disclosure_text_truncates`, `::test_disclosure_text_missing_document_raises`, `::test_disclosure_text_rejects_bad_rcept_no` |
| `disclosure_text` 의 `DartAPIError`(014) → CLI 종료 코드 1 | `tests/test_cli_mcp.py::test_cli_dart_api_error_is_one_line` |
| `disclosure_row` 필드 전체 | `tests/test_cli_mcp.py::test_cli_dart_json` |
| `stock_code` | `tests/test_cli_mcp.py::test_stock_code` |
| `watch_once` 의 `days=0, limit=None` 호출 | `tests/test_cli_mcp.py::test_watch_once_only_returns_new_items`, `::test_cli_watch_once_shows_news_and_disclosures` |
| easy 경유 | `tests/test_easy.py::test_get_disclosures_*`, `::test_read_disclosure_returns_text`, `tests/test_companies.py::test_get_disclosures_by_name` |

테스트가 없는 분기(추가 가치가 큰 순):

1. 목록 조회 중 `DartAPIError`·네트워크 오류 시 동작(H-1) — 지금은 부분 결과가 정상처럼 나온다는 사실을 고정하는 테스트도, 막는 테스트도 없다.
2. 전체 시장 경로 페이지 경계 중복(M-1) — 두 페이지에 같은 `rcept_no` 를 넣은 목 응답.
3. 정확히 10개 종목(회사별) 경계, `days=7`·`days=3660`·`days=3661` 경계.
4. 두 입력이 같은 회사로 풀리는 경우(`["삼성전자", "005930"]`) — 회사 중복 제거(`:110`)와 호출 1회.
5. `disclosure_row` 의 제목 공백 접기(`:160`) — 지금 공백 테스트(`test_cli_dart_collapses_title_whitespace`)는 텍스트 출력 경로(`cli.py:101`)만 본다.
6. `ticker_codes` 의 이름 + `dart` 있음 경로(`:65-66`)와 이름·ETF 코드 혼합(L-3).
7. `limit=None` 이 전부를 돌려주는지.
