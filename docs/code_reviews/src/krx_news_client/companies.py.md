# src/krx_news_client/companies.py

기준 커밋: ed3ccab

## 2. 역할

사람이 입력한 종목명(`"삼성전자"`)이나 종목코드(`"005930"`·`"A005930"`)를 DART 상장사 한 곳(`Company`)으로 푼다(`src/krx_news_client/companies.py:1-12`). 근거 데이터는 DART 고유번호 목록(`corpCode.xml`)이다. 이름을 틀리게 풀면 엉뚱한 회사의 공시가 알림·백테스트에 들어가므로, 확신할 수 없으면 후보를 담아 `ValueError` 를 올린다(`companies.py:3-4`).

규칙(모듈 docstring, `companies.py:6-9`):
- 이름은 DART 정식 회사명과 같아야 한다. 띄어쓰기와 영문 대소문자만 무시한다. "현대차"는 없고 "현대자동차"가 있다 — 이런 경우 오류 메시지에 가까운 이름을 적는다.
- 같은 이름이 둘 이상이면(옛 법인과 합병 뒤 법인, 예: 삼성물산 000830·028260) DART 변경일(`modify_date`)이 가장 최근인 곳을 고른다. 변경일까지 같으면 고르지 않고 오류다. 이 휴리스틱은 의도된 설계다.
- 목록(zip 약 3.6MB)은 프로세스 메모리에 하루 둔다. 디스크에는 쓰지 않는다(`companies.py:11`). CLAUDE.md 의 "캐시 계층을 넣지 않는다"와 별개로 이 하루짜리 인메모리 캐시는 의도된 것이다.

### 이 모듈을 부르는 곳

| 호출부 | 쓰는 이름 |
|---|---|
| `src/krx_news_client/queries.py:12` (import) | `check_ticker`, `load_companies`, `looks_like_code` |
| `src/krx_news_client/queries.py:60`, `:93` | `check_ticker` (요청 전 형식 검사) |
| `src/krx_news_client/queries.py:61` | `looks_like_code` (코드만인지 판정) |
| `src/krx_news_client/queries.py:65`, `:109` | `load_companies` (이름 풀이, 회사별 검색의 `corp_code`) |
| `src/krx_news_client/easy.py:20` (import), `:155` | `load_companies(...).resolve(...)` (`find_company`) |
| `src/krx_news_client/__init__.py:3`, `:49` | `CompanyDirectory` 를 패키지 최상위로 공개 |
| `tests/conftest.py:49-56` | `clear_cache` (테스트마다 autouse 로 비운다) |
| `tests/test_companies.py:17`, `:24`, `:33` | `CompanyDirectory.from_corp_code_xml`, `load_companies` |

CLI(`cli.py`)와 MCP 서버(`mcp_server.py`)는 이 모듈을 직접 부르지 않고 `queries` 를 거친다.

### 이 모듈이 import 하는 것

- 표준: `difflib`(가까운 이름 제안), `time`(`monotonic` 캐시 시각), `collections.defaultdict`, `collections.abc.Iterable` (`companies.py:16-19`)
- `krx_news_client.models.schemas.Company` (`companies.py:21`)
- `krx_news_client.scrapers.dart` 의 `DartScraper`·`parse_corp_code_xml` (`companies.py:22`)
- `krx_news_client.scrapers.toss.normalize_stock_code` (`companies.py:23`)

## 3. 공개 인터페이스

| 이름 | 종류 | 시그니처 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| `CACHE_SECONDS` | `int` 상수 (`companies.py:26`) | — | `86400` | — | 회사 목록 재사용 시간(초). 바꾸면 `load_companies` 의 만료가 바뀐다. 문서(`easy.py:150` "하루 동안", `dart.py:302` "하루 동안")에 "하루"가 적혀 있다 |
| `_cache` | 모듈 전역 `dict[str, tuple[float, CompanyDirectory]]` (`companies.py:28`) | — | — | — | 키는 `"directory"` 하나. 값은 `(time.monotonic() 시각, 디렉터리)` |
| `clear_cache` | 함수 (`companies.py:31-33`) | `clear_cache() -> None` | `None` | 없음 | 캐시를 비운다 |
| `_key` | 비공개 함수 (`companies.py:36-37`) | `_key(name: str) -> str` | 정규화 키 | `AttributeError`(문자열이 아닐 때) | 모든 공백 제거 + `casefold()` |
| `looks_like_code` | 함수 (`companies.py:40-43`) | `looks_like_code(value: str) -> bool` | 6자리 코드 꼴인가 | 없음 | `A` 접두 허용, ASCII 영숫자 6자, **첫 글자 숫자** |
| `check_ticker` | 함수 (`companies.py:46-59`) | `check_ticker(value: str) -> str` | 코드면 6자리, 이름이면 앞뒤 공백 제거한 문자열 | `ValueError` (빈 값, 숫자만인데 6자리가 아님) | 이름 풀이(다운로드) 전에 오타를 잡는다 |
| `CompanyDirectory` | 클래스 (`companies.py:62-111`) | `CompanyDirectory(companies: Iterable[Company])` | — | — | 코드·이름 색인 |
| `CompanyDirectory.companies` | 인스턴스 속성 (`companies.py:66`) | — | `list[Company]` | — | 입력 순서 그대로 |
| `CompanyDirectory.from_corp_code_xml` | 클래스 메서드 (`companies.py:72-75`) | `from_corp_code_xml(content: bytes) -> CompanyDirectory` | 디렉터리 | `zipfile.BadZipFile`, `lxml.etree.XMLSyntaxError`, `IndexError`(빈 zip) 등 | 테스트·오프라인용. zip 또는 압축 푼 XML |
| `CompanyDirectory.__len__` | 메서드 (`companies.py:77-78`) | `len(directory)` | 상장사 수 | — | |
| `CompanyDirectory.resolve` | 메서드 (`companies.py:80-101`) | `resolve(query: str) -> Company` | `Company` | `ValueError` (형식, 목록에 없는 코드, 없는 이름, 동명 동률) | 메시지에 후보·안내를 담는다 |
| `CompanyDirectory._suggest` | 비공개 메서드 (`companies.py:103-111`) | `_suggest(text: str) -> str` | 오류 메시지 꼬리 | 없음 | 가까운 이름 최대 5개 |
| `load_companies` | `async` 함수 (`companies.py:114-121`) | `load_companies(dart: DartScraper) -> CompanyDirectory` | 디렉터리(캐시 또는 새로 받음) | `DartAPIError`, `DartQuotaExceededError`, httpx 예외, 파싱 예외 | 엄격 경로 |

`Company` 모델의 필드(`corp_code`·`name`·`stock_code`·`eng_name`·`modify_date`, frozen)는 `schemas.py.md` 에 정리했다.

## 4. 데이터 흐름

### 4.1 회사 목록 적재

```mermaid
sequenceDiagram
    participant C as 호출부 (queries / easy)
    participant L as load_companies
    participant K as _cache
    participant D as DartScraper
    participant API as opendart.fss.or.kr
    C->>L: load_companies(dart)
    L->>K: _cache.get("directory") (116)
    alt 있고 monotonic 경과 < 86400초 (117)
        K-->>L: (t, directory)
        L-->>C: 캐시된 directory (118)
    else 없거나 만료
        L->>D: fetch_companies() (119)
        D->>API: GET /api/corpCode.xml?crtfc_key=… (dart.py:305, 321)
        alt zip (PK)
            API-->>D: zip 약 3.6MB
            D->>D: parse_corp_code_xml → 종목코드 있는 행만 Company (dart.py:98-118)
        else 상태 020
            D->>API: 다음 키로 재시도 (dart.py:320-336)
        else 013
            D-->>L: DartAPIError("013 no data") (dart.py:306-307)
        else 그 밖 상태
            D-->>L: DartAPIError (dart.py:332-333)
        end
        D-->>L: list[Company]
        L->>L: CompanyDirectory(...) 색인 생성 (119)
        L->>K: _cache["directory"] = (monotonic(), directory) (120)
        L-->>C: directory (121)
    end
```

- 캐시 키는 고정 문자열 `"directory"` 하나라 어떤 `DartScraper`(어떤 API 키)로 받았든 같은 목록을 공유한다. 목록은 공개 데이터라 키별로 나눌 이유가 없다.
- 만료 판정은 `time.monotonic()` 차이다(`companies.py:117`). 벽시계 변경(NTP 보정, 서머타임)에 영향을 받지 않는다. 만료 시각을 넘긴 뒤 첫 호출이 새로 받는다. 새로 받는 중 실패하면 예전 목록으로 되돌아가지 않고 예외가 올라간다(엄격).
- `dart.fetch_companies()` 는 `BaseScraper._request` 의 재시도(429·5xx·네트워크 오류, `base.py:124-156`)를 거친다. DART 는 지연 0 이다(`dart.py:143-144`).

### 4.2 이름·코드 풀이 (`resolve`)

```mermaid
flowchart TD
    Q[query] --> A["check_ticker(query) (85)"]
    A -- ValueError --> X0[빈 값·숫자만 6자리 아님]
    A --> B{"looks_like_code(text) ? (86)"}
    B -- 예 --> C["_by_code.get(text) (87)"]
    C -- None --> X1["ValueError: not in DART's company list (ETF 안내) (88-92)"]
    C -- 찾음 --> R1[Company]
    B -- 아니오 --> D["candidates = _by_name[_key(text)] (94)"]
    D -- 없음 --> X2["ValueError: no listed company named … + _suggest (95-96)"]
    D -- 있음 --> E["modify_date 내림차순 정렬 (97)"]
    E --> F{"후보 2개 이상이고 1·2위 modify_date 같음 ? (98)"}
    F -- 예 --> X3["ValueError: matches more than one company: 코드 (이름), … Use the code. (99-100)"]
    F -- 아니오 --> R2["ranked[0] (101)"]
```

- 코드 판정은 `looks_like_code` 다: `normalize_stock_code` 후 6자, ASCII, 영숫자, 첫 글자 숫자(`companies.py:42-43`). 그래서 `"SIMPAC"`(실제 상장사 이름, 6자 영문)은 이름으로 처리된다(`tests/test_companies.py:86-89`). 새 코드 꼴 `"0068Y0"` 은 코드다.
- 이름 키는 `_key` — 모든 공백(`str.split()` 기준: 스페이스·탭·개행·전각 공백 등) 제거 + `casefold()` (`companies.py:36-37`). `" 삼성 전자 "` → `"삼성전자"`, `"sk하이닉스"` → `"sk하이닉스"` 로 `"SK하이닉스"` 와 같다(`tests/test_companies.py:77-83`). 유니코드 정규화(NFKC)는 하지 않아 전각 영문(`ＳＫ`)은 다른 키다.

## 5. 함수·클래스별 상세

### `CACHE_SECONDS`, `_cache` — `companies.py:25-28`

- `CACHE_SECONDS = 24 * 60 * 60` (`:26`).
- `_cache` 는 모듈 전역 dict 다(`:28`). 타입 주석이 아래에서 정의되는 `CompanyDirectory` 를 가리키지만 `from __future__ import annotations` (`:14`) 덕에 평가되지 않는다.
- 스레드: 읽기(`get`)와 쓰기(`__setitem__`)·`clear()` 는 각각 dict 단일 연산이라 GIL(그리고 free-threaded 빌드의 dict 내부 잠금) 아래에서 원자적이다. 값은 `(float, CompanyDirectory)` 튜플을 통째로 바꾸므로 읽는 쪽이 반쯤 바뀐 값을 볼 일이 없다. `CompanyDirectory` 는 생성 후 바꾸는 메서드가 없어 여러 스레드가 같이 읽어도 안전하다.

### `clear_cache()` — `companies.py:31-33`

- `_cache.clear()`. 다음 `load_companies` 가 다시 받는다. 테스트 격리용으로 `tests/conftest.py:49-56` 가 매 테스트 앞뒤로 부른다.

### `_key(name)` — `companies.py:36-37`

- `"".join(name.split()).casefold()`. 빈 문자열 → `""`. 부작용 없음.

### `looks_like_code(value)` — `companies.py:40-43`

- `code = normalize_stock_code(value)` — `str(value or "").strip()` 후, 7자이고 `A` 로 시작하면 앞 글자 제거(`toss.py:129-138`).
- `len(code) == 6 and code.isascii() and code.isalnum() and code[0].isdigit()`.
- 경계: `"005930"` 참, `"A005930"` 참, `"0068Y0"` 참, `"0068y0"`(소문자) 참, `"a005930"`(소문자 `a`) 거짓(7자, 벗기지 않음), `"SIMPAC"` 거짓, `"5930"` 거짓, `None` 거짓.

### `check_ticker(value)` — `companies.py:46-59`

- `text = str(value or "").strip()` (`:51`). `None`·`""` → `""`. 정수 `5930` → `"5930"`.
- 코드 꼴이면 `normalize_stock_code(text)` 로 6자리 반환(`:52-53`). 대소문자는 바꾸지 않는다(7절 L-1).
- 빈 문자열이거나 숫자만(`isdigit()`)이면 `ValueError` (`:54-58`). 메시지: `ticker must be a 6-character KRX code like 005930 or a company name like 삼성전자, got {value!r}`.
- 그 밖(이름으로 보이는 값)은 공백을 뗀 원문 반환(`:59`). 예: `"05930A"`(5자 영숫자 + 문자) → 숫자만이 아니므로 이름으로 취급되어, 이후 이름 풀이 단계에서 "no listed company named" 로 실패한다.

### `class CompanyDirectory` — `companies.py:62-111`

#### `__init__(companies)` — `:65-70`

- `self.companies = list(companies)` — 이터러블을 한 번 소비(`:66`).
- `self._by_code = {c.stock_code: c for c in self.companies}` (`:67`) — 같은 `stock_code` 가 둘이면 **나중 것**이 남는다(경고 없음).
- `self._by_name = defaultdict(list)` 에 `_key(c.name)` 별로 전부 쌓는다(`:68-70`) — 동명 회사는 리스트로 보존.
- 빈 입력이면 빈 색인. 이후 모든 `resolve` 가 실패한다.

#### `from_corp_code_xml(content)` — `:72-75`

- `parse_corp_code_xml(content)` (`dart.py:98-118`) 결과로 생성. `content[:2] == b"PK"` 면 zip 첫 항목을 읽고, 아니면 XML 로 본다. `huge_tree=True, resolve_entities=False, no_network=True` 파서(`dart.py:104`). `stock_code` 가 빈(공백만 있는) 행은 버린다(`dart.py:107-108`; 비상장 "다코" 행, `tests/conftest.py:34`).

#### `__len__()` — `:77-78`

- 상장사 수.

#### `resolve(query)` — `:80-101`

- 4.2 그림의 순서. 세부:
  - 정렬 키 `modify_date` 는 `"YYYYMMDD"` 문자열이라 사전순 = 날짜순(`:97`). 값이 빈 문자열이면 가장 오래된 것으로 취급된다.
  - 동률 판정은 1·2위만 본다(`:98`). 3개가 있고 1위만 유일하게 최신이면 1위를 고른다.
  - 동률 메시지는 **모든** 후보를 `코드 (이름)` 으로 나열한다(`:99`).
- 예외는 모두 `ValueError` 이고 HTTP 는 없다(디렉터리가 이미 메모리에 있다).

#### `_suggest(text)` — `:103-111`

- `names = {_key(c.name): c for c in self.companies}` (`:105`) — 정규화 키 → 회사(동명이면 나중 것 하나만).
- `difflib.get_close_matches(key, names, n=5, cutoff=0.6)` (`:106`) — 약 4천 개 이름에 대해 유사도 0.6 이상 최대 5개.
- 모자라면 `key` 를 부분 문자열로 포함하는 이름으로 5개까지 채운다(`:107`). 예: `"현대차"` → `"현대차증권"` 은 부분 문자열, `"현대자동차"` 는 유사도로 잡힌다(CHANGELOG 의 예).
- 하나도 없으면 `" Use the formal name as DART lists it, or the 6-digit code."` (`:108-109`), 있으면 `" Did you mean: 이름 (코드), …?"` (`:110-111`).
- 부작용 없음. 호출마다 `names` dict 를 새로 만든다(오류 경로에서만 불리므로 비용 무시 가능).

### `load_companies(dart)` — `companies.py:114-121`

- 캐시 확인(`:116-118`) → 미스면 `await dart.fetch_companies()` (`:119`) → 디렉터리 생성 → 캐시 저장(`:120`) → 반환.
- 캐시 저장 시각은 다운로드가 **끝난 뒤**의 `monotonic()` 이다.
- 확인(`:116`)과 저장(`:120`) 사이에 `await` 가 있어, 같은 루프의 다른 코루틴이나 다른 스레드(동기 함수의 작업 스레드)가 동시에 첫 호출을 하면 둘 다 다운로드한다(7절 L-2). 결과는 둘 다 올바르고, 나중에 끝난 쪽이 캐시를 덮어쓴다.
- 받은 목록이 비어 있어도 그대로 하루 캐시된다(7절 L-3).

## 6. 오류·예외 모델

| 경로 | 언제 | 호출부가 보는 것 |
|---|---|---|
| `check_ticker` `ValueError` (`:54-58`) | 빈 값, 숫자만인데 6자리가 아님 | 요청 전에 올라간다. CLI 종료 코드 2(`cli.py:403-405`), MCP `ToolError`(`mcp_server.py:87-88`) |
| `resolve` 목록에 없는 코드 `ValueError` (`:88-92`) | ETF·ETN·오타 코드 | "ETF·ETN and other funds do not file DART disclosures; check the code." |
| `resolve` 없는 이름 `ValueError` (`:95-96`) | 정식 이름이 아님 | `_suggest` 의 후보 목록이 메시지에 붙는다 |
| `resolve` 동명 동률 `ValueError` (`:98-100`) | 같은 이름, 같은 `modify_date` | 후보 코드 전부 + "Use the code." |
| `load_companies` → `DartQuotaExceededError` (`dart.py:334-336`) | 모든 키 020 | 그대로 |
| `load_companies` → `DartAPIError` (`dart.py:306-307`, `:332-333`) | 013(데이터 없음) 또는 그 밖 상태(010 잘못된 키 등) | 그대로. CLI 종료 코드 1 |
| httpx `HTTPStatusError`·`RequestError` (`base.py:133-154`) | 4xx(재시도 안 함), 429·5xx·네트워크(재시도 소진) | 메시지의 `crtfc_key` 는 `***` 로 가려져 올라간다(`base.py:136`, `:147`) |
| `from_corp_code_xml` 파싱 예외 | 깨진 zip·XML | `BadZipFile`·`XMLSyntaxError` 등이 그대로 |

## 7. 리뷰 소견

### L-1 (Low) — 소문자 영숫자 코드를 대문자로 바꾸지 않아 조용히 빠진다

- 위치: `src/krx_news_client/companies.py:52-53` (`looks_like_code` 는 `:43` 에서 소문자를 허용)
- 문제: `"0068y0"` 은 코드로 판정되지만 그대로(소문자) 돌려준다. DART·연합뉴스의 코드는 대문자(`0068Y0`)다.
- 실패 시나리오:
  - 전체 시장 경로(종목 11개 이상) `recent_disclosures(dart, tickers=[…10개…, "0068y0"])` → `ticker_codes` 가 HTTP 없이 `"0068y0"` 을 필터 집합에 넣고(`queries.py:61-62`) `d.ticker in codes`(`queries.py:125`)가 절대 참이 되지 않아 그 종목 공시가 오류 없이 빠진다.
  - `krx-news news -t 0068y0` 도 같은 이유로 "조건에 맞는 기사가 없습니다".
  - 회사별 경로에서는 `_by_code.get("0068y0")` 가 실패해 "not in DART's company list" 로 드러난다(오해의 소지가 있는 메시지).
- 제안:

```python
# before
if looks_like_code(text):
    return normalize_stock_code(text)
# after
if looks_like_code(text):
    return normalize_stock_code(text).upper()
```

- 확신도: CONFIRMED.

### L-2 (Low) — 첫 적재가 겹치면 회사 목록을 여러 번 받는다 (캐시 스탬피드)

- 위치: `src/krx_news_client/companies.py:116-120`
- 문제: 캐시 확인과 저장 사이에 `await dart.fetch_companies()` 가 있다. 같은 루프의 동시 코루틴, 또는 `easy` 동기 함수를 여러 스레드에서 동시에 부를 때(각자 `asyncio.run` 루프) 모두 캐시 미스를 보고 각자 3.6MB 를 받는다.
- 실패 시나리오: 캐시가 빈 프로세스에서 `asyncio.gather(*(recent_disclosures(dart, tickers=[t]) for t in 종목20개))` 처럼 회사별 조회를 동시에 띄우면 첫 회에 `corpCode.xml` 을 20번 받는다(DART 호출 20건, 약 72MB 전송, 메모리에 일시적으로 디렉터리 20개). 결과 정확성에는 문제가 없다 — 데이터 경합·손상은 없다(4절·5절의 스레드 설명).
- 제안: 같은 루프 안의 중복만 막으려면 진행 중인 작업을 공유한다. 루프가 다른 스레드는 따로 받아도 된다고 문서화한다.

```python
# before
directory = CompanyDirectory(await dart.fetch_companies())
# after (루프별 in-flight task 공유)
loop = asyncio.get_running_loop()
task = _inflight.get(loop)
if task is None:
    task = _inflight[loop] = loop.create_task(dart.fetch_companies())
try:
    directory = CompanyDirectory(await task)
finally:
    _inflight.pop(loop, None)
```

- 확신도: CONFIRMED (중복 다운로드), 영향은 비용뿐이다.

### L-3 (Low) — 빈 회사 목록도 하루 동안 캐시되어 오해를 부르는 오류가 이어진다

- 위치: `src/krx_news_client/companies.py:119-120` (→ `src/krx_news_client/scrapers/dart.py:106-118`)
- 문제: `parse_corp_code_xml` 은 `<list>` 요소와 `stock_code` 자식에 기대어 상장사만 고른다. DART 가 태그 이름을 바꾸거나 zip 첫 항목이 다른 파일이면 오류 없이 `[]` 가 된다. 빈 디렉터리가 24시간 캐시되고, 모든 조회가 "005930 is not in DART's company list. ETF·ETN …" 같은 엉뚱한 메시지로 실패한다.
- 실패 시나리오: DART 스키마 변경 당일, `get_disclosures(["005930"])` 가 "ETF 는 공시가 없다"는 메시지로 실패하고, 프로세스를 재시작하기 전까지(최대 하루) 계속 같은 메시지가 난다.
- 제안: 비정상적으로 작은 목록은 캐시하지 않고 오류로 올린다.

```python
# before
directory = CompanyDirectory(await dart.fetch_companies())
# after
companies = await dart.fetch_companies()
if not companies:
    raise DartAPIError("DART corpCode.xml had no listed companies; format may have changed")
directory = CompanyDirectory(companies)
```

- 확신도: PLAUSIBLE (스키마 변경은 가정이다. 빈 결과가 그대로 캐시되는 것은 CONFIRMED).

### Nit

- `src/krx_news_client/companies.py:67` — 같은 `stock_code` 가 목록에 둘 있으면 나중 것이 조용히 이긴다. 이름 쪽(`:68-70`)은 동명을 보존하고 동률이면 오류를 내는 것과 대칭이 아니다. 실제로 일어나는지는 확인하지 못했다. PLAUSIBLE.
- `src/krx_news_client/companies.py:37` — NFKC 정규화가 없어 전각 영문 입력(`ＳＫ하이닉스`)은 이름 키가 다르다. 오류 메시지가 후보를 보여 주므로 조용한 실패는 아니다. CONFIRMED.
- `src/krx_news_client/companies.py:105` — `_suggest` 의 `names` 는 동명 회사 중 하나만 남겨, 제안 목록에 동명 회사의 코드가 하나만 나온다. CONFIRMED, 영향 미미.

### 의도된 설계(결함 아님)와 잔여 위험

- 하루짜리 인메모리 캐시(`:11`, `:26-28`)는 의도된 것이다. CLI 한 번 실행마다 프로세스가 새로 떠서 회사별 조회(`krx-news dart -t 005930`)는 매번 3.6MB 를 받는다 — 디스크 캐시를 넣지 않는다는 결정의 비용이다.
- 동명 회사에서 `modify_date` 최신을 고르는 규칙(`:97-101`)은 docstring 에 적힌 결정이다. `modify_date` 는 상장 상태가 아니라 DART 레코드 변경일이므로, 상장폐지된 옛 법인의 레코드가 나중에 수정되면 옛 법인이 뽑힐 수 있다는 잔여 위험이 있다(PLAUSIBLE). 그래서 회사명보다 코드 입력이 안전하다는 안내(`:100` "Use the code.")가 의미가 있다.

### 확인했고 문제없는 것

- 모듈 캐시의 스레드 안전성: dict 단일 연산과 튜플 통째 교체, 생성 후 불변인 디렉터리 — 데이터 손상·반쪽 읽기 없음.
- 코드/이름 판정: 첫 글자 숫자 조건으로 `SIMPAC` 같은 6자 영문 이름을 코드로 오인하지 않는다(`tests/test_companies.py:86-89`).
- 숫자만인 오타(`"5930"`, `"12"`)는 다운로드 전에 막힌다(`:54-58`, `tests/test_companies.py:112-115`).
- 캐시 만료가 단조 시계 기준이라 벽시계 변경에 흔들리지 않는다(`:117`).
- XML 파서가 외부 엔티티·네트워크를 끈다(`dart.py:104`).

## 8. 테스트 커버리지

| 동작 | 테스트 |
|---|---|
| `fetch_companies` 가 상장사만, 필드 매핑 | `tests/test_companies.py::test_fetch_companies_keeps_listed_only` |
| `fetch_companies` 오류 상태 → `DartAPIError` | `tests/test_companies.py::test_fetch_companies_raises_on_error_status` |
| `fetch_companies` 한도 초과 → 다음 키 | `tests/test_companies.py::test_fetch_companies_rotates_key_on_quota` |
| 이름·공백·코드·`A` 접두로 풀이 | `tests/test_companies.py::test_resolve_name_or_code` |
| 영문 대소문자 무시 | `tests/test_companies.py::test_resolve_ignores_latin_case` |
| 6자 영문 이름은 이름 | `tests/test_companies.py::test_resolve_six_letter_latin_name_is_a_name` |
| 동명 → 최신 `modify_date` | `tests/test_companies.py::test_resolve_same_name_picks_current_company` |
| 동명 동률 → 오류(두 코드 나열) | `tests/test_companies.py::test_resolve_refuses_to_guess_between_equals` |
| 없는 이름 → 가까운 이름 제안 | `tests/test_companies.py::test_resolve_unknown_name_suggests_close_ones`, `tests/test_cli_mcp.py::test_mcp_unknown_company_name_suggests` |
| 목록에 없는 코드 → ETF 안내 | `tests/test_companies.py::test_resolve_code_missing_from_dart` |
| 형식 오류(`"12"`, `"5930"`, `""`) | `tests/test_companies.py::test_resolve_rejects_malformed_codes` |
| 캐시: 같은 객체, 다운로드 1회 | `tests/test_companies.py::test_load_companies_downloads_once_per_day` |
| `find_company` | `tests/test_companies.py::test_find_company` |
| 캐시 격리 | `tests/conftest.py::_fresh_company_cache` (autouse 픽스처) |

테스트가 없는 분기:

1. 캐시 만료 — `time.monotonic` 을 몽키패치해 `CACHE_SECONDS` 경과 후 다시 받는지(`:117`).
2. `_suggest` 의 후보 없음 분기(`:108-109`)와 부분 문자열 보충(`:107`).
3. `from_corp_code_xml` 에 압축 푼 XML 바이트(`dart.py:100` 의 비-zip 분기).
4. 소문자 영숫자 코드(L-1).
5. 빈 목록 캐시(L-3)와 동시 첫 적재(L-2).
6. `__len__`.
