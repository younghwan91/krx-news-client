# src/krx_news_client/easy.py

기준 커밋: ed3ccab

## 2. 역할

`await` 없이 한 줄로 부르는 동기 입구다(`src/krx_news_client/easy.py:1-9`). `asyncio` 를 모르는 사용자(스크립트, Jupyter)가 처음 만나는 API 이고, README 빠른 시작이 이 함수들로 세 줄이다(CHANGELOG Unreleased). 각 함수는 스크레이퍼를 열어 한 번 부르고 닫는다. 폴링처럼 여러 번 부를 때는 비동기 클래스(`YonhapScraper` 등)를 직접 쓰는 편이 연결을 재사용해 빠르다(`easy.py:3-5`).

이미 이벤트 루프가 도는 곳(Jupyter 셀, `async def` 안)에서는 `asyncio.run` 을 쓸 수 없어 별도 스레드의 새 루프에서 돌린다. 결과와 예외는 그대로 돌아온다(`easy.py:7-8`).

### 이 모듈을 부르는 곳

| 호출부 | 쓰는 이름 |
|---|---|
| `src/krx_news_client/__init__.py:5-11` | `find_company`, `get_disclosures`, `get_news`, `read_disclosure`, `search_news` 를 패키지 최상위로 다시 내보낸다(`__all__` `:73-77`) |
| `tests/test_easy.py:11-18` | 다섯 함수 중 네 개 |
| `tests/test_companies.py:15-22` | `find_company`, `get_disclosures` |
| `tests/test_readme_gallery.py:84-88` | README 빠른 시작(`get_news` 등)을 실행 |

src 안의 다른 모듈(CLI·MCP)은 이 모듈을 쓰지 않는다 — 둘 다 비동기로 `queries` 를 직접 부른다.

### 이 모듈이 import 하는 것

- 표준: `asyncio`, `collections.abc.Coroutine`·`Sequence`, `concurrent.futures.ThreadPoolExecutor`, `datetime.date`·`datetime`, `typing.Any`·`TypeVar` (`easy.py:13-17`)
- `krx_news_client.queries` (모듈째, `easy.py:19`) — `recent_disclosures`, `disclosure_text`
- `krx_news_client.companies.load_companies` (`easy.py:20`)
- `krx_news_client.models.schemas` 의 `Company`·`Disclosure`·`NewsArticle` (`easy.py:21`, 반환 타입)
- `krx_news_client.scrapers.dart.DartScraper` (`easy.py:22`)
- `krx_news_client.scrapers.naver.NaverNewsScraper` (`easy.py:23`)
- `krx_news_client.scrapers.yonhap` 의 `DEFAULT_FEEDS`·`YonhapScraper` (`easy.py:24`)

## 3. 공개 인터페이스

| 이름 | 종류 | 시그니처 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| `T` | `TypeVar` (`easy.py:26`) | — | — | — | `_run` 의 반환 타입 |
| `_run` | 비공개 함수 (`easy.py:29-35`) | `_run(coro: Coroutine[Any, Any, T]) -> T` | 코루틴 결과 | 코루틴이 올린 예외 그대로 | 루프 유무로 경로 선택 |
| `_dart` | 비공개 함수 (`easy.py:38-39`) | `_dart(api_key: str \| None) -> DartScraper` | 스크레이퍼 | `ValueError` (`from_env` 에 키 없음) | `api_key` 가 truthy 면 그 키 하나 |
| `get_news` | 함수 (`easy.py:42-67`) | `get_news(feeds: str \| Sequence[str] = DEFAULT_FEEDS, *, tickers: Sequence[str] \| None = None, limit: int \| None = None) -> list[NewsArticle]` | 연합뉴스 기사, 최신순 | `ValueError`(모르는 피드), `YonhapFeedError`, httpx 예외 | 키 없음. `strict=True` 로 부른다 |
| `search_news` | 함수 (`easy.py:70-92`) | `search_news(query: str, *, limit: int = 100, since: date \| datetime \| None = None, tickers: Sequence[str] \| None = None) -> list[NewsArticle]` | 네이버 뉴스, 최신순 | `NaverKeyMissingError`(`ValueError` 하위), `ValueError`(인자), `NaverAPIError`, httpx 예외 | `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET` 필요 |
| `get_disclosures` | 함수 (`easy.py:95-130`) | `get_disclosures(tickers: Sequence[str] \| None = None, *, keyword=None, days: int = 1, market=None, include_corrections: bool = False, limit: int \| None = None, api_key: str \| None = None) -> list[Disclosure]` | DART 공시, 접수번호 역순 | `ValueError`(키 없음·인자·이름 풀이), `DartAPIError`, `DartQuotaExceededError` | `limit` 기본 `None`(전부). `queries.recent_disclosures` 의 기본 50, CLI 30, MCP 30 과 다르다 |
| `read_disclosure` | 함수 (`easy.py:133-143`) | `read_disclosure(rcept_no: str, *, max_chars: int = 8000, api_key: str \| None = None) -> str` | 원문 텍스트 | `ValueError`(키 없음·형식·문서 없음), `DartAPIError`, `DartQuotaExceededError` | |
| `find_company` | 함수 (`easy.py:146-157`) | `find_company(name_or_code: str, *, api_key: str \| None = None) -> Company` | `Company` | `ValueError`(키 없음·형식·풀이 실패), `DartAPIError`, `DartQuotaExceededError` | 회사 목록을 하루 메모리에 둔다 |

이 모듈이 기대는 외부 상수: `yonhap.DEFAULT_FEEDS = ("market",)` (`yonhap.py:43`), `yonhap.FEEDS` 의 키 `market`·`economy`·`industry`·`news` (`yonhap.py:37-42`), `naver.MAX_START + MAX_DISPLAY - 1 = 1099` (`naver.py:43-44`, `:186`), `queries.MAX_DAYS`·`MAX_COMPANY_DAYS` (docstring `easy.py:110-111` 에 7·3660 으로 하드코딩).

## 4. 데이터 흐름

### 4.1 `_run` — 동기/스레드 경로 선택

```mermaid
flowchart TD
    A["공개 함수가 fetch() 코루틴 객체를 만든다"] --> B["_run(coro) (29)"]
    B --> C{"asyncio.get_running_loop() (31)"}
    C -- RuntimeError: 이 스레드에 도는 루프 없음 --> D["asyncio.run(coro) (33)<br/>새 루프, 끝나면 닫음"]
    C -- 루프 있음 (Jupyter, async def 안) --> E["ThreadPoolExecutor(max_workers=1) (34)"]
    E --> F["pool.submit(asyncio.run, coro) (35)<br/>작업 스레드에 새 루프"]
    F --> G[".result() — 호출 스레드는 끝날 때까지 블록"]
    G --> H["with 종료: shutdown(wait=True)"]
    D --> R[결과 또는 예외]
    H --> R
```

- 코루틴 객체는 호출 스레드에서 만들어지지만 아직 시작되지 않았으므로 어느 루프에도 묶여 있지 않다. 작업 스레드의 `asyncio.run` 이 처음 실행한다.
- 스크레이퍼는 코루틴 **안에서** 만들어지므로(`async with YonhapScraper()` 등) httpx 클라이언트가 그 루프에 묶인다(`base.py:82-102`). 스레드 사이에 공유되는 연결이 없다.
- 작업 스레드에서 난 예외는 `Future.result()` 가 호출 스레드에서 같은 예외 객체로 다시 올린다.

### 4.2 함수별 흐름

| 함수 | 단계 | 도달하는 엔드포인트 |
|---|---|---|
| `get_news` | `names` 정리(`:59`) → `wanted = set(tickers or [])` (`:60`) → `YonhapScraper().scrape_news(names, strict=True)` (`:63-64`) → 피드별 `fetch_feed` → `parse_feed`, `id` 로 피드 간 중복 제거, `published_at` 내림차순(`yonhap.py:103-118`) → `wanted` 와 교집합이 있는 기사만(`:66`) → `limit` 자르기(`:67`) | `GET https://www.yna.co.kr/rss/{feed}.xml` (`yonhap.py:34`, `:124`) |
| `search_news` | `NaverNewsScraper.from_env()` (`:89`, `naver.py:115-127`) → `search_news(query, limit, since, tickers)` (`:90`) → `display = min(100, 남은 수)` 로 `start` 를 넘기며 `id` 중복 제거, `since` 이전 제외, 최신순 정렬(`naver.py:186-214`) | `GET https://openapi.naver.com/v1/search/news.json` (`naver.py:40`, `:148-155`), 헤더 `X-Naver-Client-Id`·`X-Naver-Client-Secret` |
| `get_disclosures` | `_dart(api_key)` (`:119`) → `queries.recent_disclosures(dart, tickers=list(tickers or []), …)` (`:120-128`) | `list.json` (+ 회사별이면 `corpCode.xml`) — `queries.py.md` 4.1 |
| `read_disclosure` | `_dart(api_key)` (`:140`) → `queries.disclosure_text(dart, rcept_no, max_chars=…)` (`:141`) | `document.xml` |
| `find_company` | `_dart(api_key)` (`:154`) → `load_companies(dart)` → `.resolve(name_or_code)` (`:155`) | `corpCode.xml` (캐시 미스일 때만) |

정렬·중복·한도:
- `get_news`: 정렬과 중복 제거는 `YonhapScraper.scrape_news` 가 한다(`yonhap.py:116-118`). 종목 필터 **뒤에** `limit` 을 적용한다(`:66-67`). 피드는 섹션별 최신 약 120건 스냅샷이라 과거로 넘기지 못한다(`yonhap.py:15-16`).
- `search_news`: `limit` 은 1~1099, 범위 밖이면 요청 전 `ValueError` (`naver.py:186-187`). `since` 가 `date` 면 그날 00:00 KST, naive `datetime` 이면 KST 로 본다(`naver.py:264-269`).
- `get_disclosures`: `queries.recent_disclosures` 의 규칙 그대로(종목 1~10개면 회사별 최대 3660일, 아니면 전체 시장 최대 7일; 정정 기본 제외; 접수번호 역순).

시간대: 이 모듈은 시각을 직접 만들지 않는다. 기사 `published_at` 은 RSS `pubDate`·네이버 `pubDate` 를 KST tz 로 바꾼 값(`yonhap.py:66-76`, `naver.py:77-86`), 공시는 접수일 00:00 KST(`dart.py:438`)다. `search_news` 의 `since` 해석만 KST 기준이다.

## 5. 함수·클래스별 상세

### `T = TypeVar("T")` — `easy.py:26`

- `_run` 이 코루틴의 결과 타입을 그대로 돌려준다는 것을 타입 검사기에 알린다.

### `_run(coro)` — `easy.py:29-35`

- `asyncio.get_running_loop()` 가 `RuntimeError` 면(이 스레드에 도는 루프 없음) `asyncio.run(coro)` (`:30-33`). 새 루프를 만들고 끝나면 닫는다. 남은 비동기 제너레이터·기본 executor 도 정리한다.
- 루프가 돌고 있으면 `ThreadPoolExecutor(max_workers=1)` 를 열어 `asyncio.run` 을 작업 스레드에 넘기고 `.result()` 로 기다린다(`:34-35`). `with` 블록을 나갈 때 `shutdown(wait=True)` 로 스레드가 끝나기를 기다린다.
- 경계·부작용:
  - 호출마다 스레드를 새로 만들고 닫는다(스레드 풀 재사용 없음).
  - 도는 루프가 있는 스레드는 `.result()` 동안 **블록된다** — 그 루프의 다른 태스크는 HTTP 가 끝날 때까지 멈춘다. Jupyter 셀에서는 기대 동작이지만, `async def` 서버 코드 안에서 부르면 서버 전체가 멈춘다(7절 L-1).
  - Ctrl+C(Jupyter 인터럽트)는 호출 스레드의 `.result()` 에서 `KeyboardInterrupt` 로 나타나지만, `with` 의 `shutdown(wait=True)` 가 작업 스레드 완료를 기다리므로 실제로는 HTTP 가 끝나야 빠져나온다(재시도 대기 `asyncio.sleep` 최대 60초 포함, `base.py:140-145`).
  - `contextvars` 는 작업 스레드로 복사되지 않는다(`ThreadPoolExecutor.submit` 은 컨텍스트를 넘기지 않는다). 이 라이브러리는 컨텍스트 변수를 쓰지 않으므로 영향 없다.
  - 공유 상태: `companies._cache`(스레드 안전, `companies.py.md` 5절), `redact.install_log_masking` 의 로거 필터 설치(두 스레드가 동시에 `DartScraper` 를 만들면 같은 로거에 필터가 두 번 붙을 수 있으나 마스킹이 멱등이라 무해, `redact.py:111-112`).

### `_dart(api_key)` — `easy.py:38-39`

- `api_key` 가 truthy 면 `DartScraper(api_key)` — 키 하나(`dart.py:146-161`). 빈 문자열·`None` 이면 `DartScraper.from_env()` — `DART_API_KEY`, `DART_API_KEY_2`, `DART_API_KEY_3` 을 모아 로테이션, 하나도 없으면 발급처(`opendart.fss.or.kr`)를 담은 `ValueError` (`dart.py:163-182`).
- `DartScraper.__init__` 가 `install_log_masking()` 을 부른다(`dart.py:156`) — 이 함수를 처음 부르는 순간 `httpx`·`httpcore`·라이브러리 로거에 마스킹 필터가 걸린다.
- `_dart` 는 코루틴 **안에서** 불린다(`:119`, `:140`, `:154`). 그래서 키 없음 `ValueError` 도 `_run` 을 거쳐 그대로 올라간다(`tests/test_easy.py:60-63`).

### `get_news(feeds, *, tickers, limit)` — `easy.py:42-67`

- `feeds` 가 `str` 이면 한 개짜리 리스트, 아니면 `list(feeds)` (`:59`). 모르는 피드 이름은 `YonhapScraper.scrape_news` 가 요청 전에 `ValueError("unknown Yonhap feed(s) …")` (`yonhap.py:104-106`; `tests/test_easy.py:32-35`).
- `wanted = set(tickers or [])` (`:60`) — 정규화·검증 없이 문자열 그대로 비교한다. 기사 `tickers` 는 제목·요약의 `[005930]` 표기에서 뽑은 대문자 6자 코드다(`yonhap.py:48`, `:57-63`). 그래서 `"A005930"`, `"삼성전자"`, `"0193k0"` 은 아무 기사와도 맞지 않아 빈 리스트가 된다(7절 M-1). `tickers` 가 문자열이면 글자 집합이 된다(7절 M-2).
- 내부 `fetch()` (`:62-64`) 는 `async with YonhapScraper()` 로 열고 `strict=True` 로 부른다 — 피드 하나라도 실패하면(HTTP 오류, `YonhapFeedError`) 빈 리스트 대신 예외(`:56` docstring).
- 필터(`:66`): `not wanted or wanted & set(a.tickers)`.
- `limit` (`:67`): `None` 이면 전부. 검증이 없어 `0` 이면 `[]`, 음수면 뒤에서 자른다(`[:-1]` → 마지막 하나 제외) (7절 Nit).

### `search_news(query, *, limit, since, tickers)` — `easy.py:70-92`

- 내부 `fetch()` (`:88-90`) 가 `NaverNewsScraper.from_env()` 로 키를 읽는다. 키가 없으면 발급 안내가 담긴 `NaverKeyMissingError` (`naver.py:120-126`).
- 인자는 그대로 `NaverNewsScraper.search_news` 에 넘긴다. `category` 는 기본 `NewsCategory.STOCK`, `sort` 는 기본 `"date"` (`naver.py:168-171`).
- `tickers` 는 결과 기사마다 앞에 붙이는 종목코드다(`naver.py:243`) — 검증하지 않는다. 문자열 하나를 주면 글자들이 종목코드로 붙는다(7절 M-2).
- 약관상 결과를 저장하거나 AI 입력으로 쓸 수 없다(`:85` docstring, `naver.py:12-18`).

### `get_disclosures(tickers, *, keyword, days, market, include_corrections, limit, api_key)` — `easy.py:95-130`

- 내부 `fetch()` (`:118-128`) 가 `_dart(api_key)` 를 `async with` 로 열고 `queries.recent_disclosures` 를 부른다. `tickers=list(tickers or [])` (`:122`) — 문자열이면 글자 리스트가 된다(7절 M-2).
- 검증(일수·한도·시장·종목 형식)과 경로 선택은 전부 `queries.recent_disclosures` 몫이다(`queries.py:93-104`).
- `tickers` 가 첫 위치 인자라 `get_disclosures("005930")` 처럼 부르기 쉽다.

### `read_disclosure(rcept_no, *, max_chars, api_key)` — `easy.py:133-143`

- `queries.disclosure_text` 위임(`:139-141`). 14자리 숫자가 아니거나 문서가 없으면 `ValueError`, DART 014 등은 `DartAPIError`.

### `find_company(name_or_code, *, api_key)` — `easy.py:146-157`

- `async with _dart(api_key)` 안에서 `(await load_companies(dart)).resolve(name_or_code)` (`:153-155`).
- 형식 검사(`check_ticker`)가 `resolve` 안에 있어, `find_company("12")` 같은 오타도 회사 목록을 먼저 받는다(캐시가 비어 있으면 3.6MB 다운로드 + DART 호출 1건) (7절 L-2).
- 목록은 프로세스 메모리에 하루 남는다(`companies.py:114-121`) — 같은 프로세스에서 다시 부르면 HTTP 없이 풀린다.

## 6. 오류·예외 모델

| 경로 | 언제 | 호출부가 보는 것 |
|---|---|---|
| `_dart` → `DartScraper.from_env` `ValueError` (`dart.py:177-181`) | `api_key` 없음 + 환경변수 없음 | `ValueError("DART API key not configured (checked: …). Get a free key at https://opendart.fss.or.kr/ …")` |
| `NaverKeyMissingError` (`naver.py:120-126`) | 네이버 키 없음 | `ValueError` 하위. 발급 안내 포함 |
| `ValueError` (`yonhap.py:104-106`) | 모르는 피드 | 요청 전 |
| `YonhapFeedError` (`yonhap.py:130-134`), httpx 예외 | RSS 가 아님·HTTP 오류 | `strict=True` 라 그대로 |
| `ValueError` (`naver.py:186-187`, `:139-146`) | `limit` 범위 밖, 빈 검색어 | 요청 전 |
| `NaverAPIError` (`naver.py:156-160`) | 네이버 오류 응답 | 401/403 이면 키 안내 포함 |
| `queries.recent_disclosures`·`disclosure_text` 의 예외 | `queries.py.md` 6절 | 그대로. 단 목록 조회 중 `DartAPIError`·네트워크 오류는 `scrape_disclosures` 가 삼켜 부분/빈 결과가 된다(`queries.py.md` H-1) |
| `CompanyDirectory.resolve` `ValueError` | 없는 이름·동률·목록에 없는 코드 | 후보가 담긴 메시지 |
| 스레드 경로의 모든 예외 | 루프가 도는 곳에서 부름 | `Future.result()` 가 같은 예외를 호출 스레드에서 다시 올린다 |

`_run` 자체는 예외를 바꾸거나 삼키지 않는다.

## 7. 리뷰 소견

### M-1 (Medium) — `get_news(tickers=…)` 가 코드를 정규화·검증하지 않아 조용한 0건이 된다

- 위치: `src/krx_news_client/easy.py:60`, `:66`
- 문제: CLI `news -t` 는 `_codes` → `queries.ticker_codes` 로 `A` 접두를 벗기고, 이름을 DART 로 풀고, 형식 오류를 막는다(`cli.py:144-153`). 같은 일을 하는 `get_news` 는 입력을 그대로 집합에 넣는다. 결과가 빈 리스트일 때 "그 종목 기사가 없다"와 "입력이 틀렸다"를 구분할 수 없다 — CLAUDE.md 의 "조용한 0건보다 예외" 방침과 어긋난다.
- 실패 시나리오:
  - `get_news(tickers=["A101000"])` → 기사 `tickers` 는 `["101000"]` → `[]`. CLI `krx-news news -t A101000` 은 같은 피드에서 1건을 보여 준다.
  - `get_news(tickers=["삼성전자"])` → 항상 `[]`. `get_disclosures(["삼성전자"])` 는 이름을 받는다(CHANGELOG "종목명으로 찾기") — 같은 패키지의 형제 함수끼리 동작이 다르다.
  - `get_news(tickers=["5930"])` → 오류 없이 `[]` (CLI 는 종료 코드 2).
- 제안: 최소한 코드는 `check_ticker` 로 다듬고, 이름은 키가 있으면 풀고 없으면 `ValueError` 로 알린다 — `queries.ticker_codes` 를 재사용하면 CLI 와 같아진다.

```python
# before
wanted = set(tickers or [])

async def fetch() -> list[NewsArticle]:
    async with YonhapScraper() as yna:
        return await yna.scrape_news(names, strict=True)

# after
async def fetch() -> tuple[set[str], list[NewsArticle]]:
    dart = DartScraper.from_env() if os.environ.get("DART_API_KEY") else None
    try:
        wanted = set(await queries.ticker_codes(list(tickers or []), dart))
    finally:
        if dart is not None:
            await dart.close()
    async with YonhapScraper() as yna:
        return wanted, await yna.scrape_news(names, strict=True)

wanted, fetched = _run(fetch())  # import os 추가; 이어서 fetched 를 wanted 로 거른다
```

- 확신도: CONFIRMED.

### M-2 (Medium) — `tickers` 에 문자열 하나를 주면 글자 단위로 처리된다

- 위치: `src/krx_news_client/easy.py:60` (`get_news`), `:122` (`get_disclosures`), `:90` (`search_news` → `naver.py:243`)
- 문제: 세 함수 모두 `Sequence[str]` 을 받는데 `str` 도 `Sequence[str]` 이라 타입 검사기가 막지 못한다. `get_disclosures` 는 `tickers` 가 **첫 위치 인자**라 `get_disclosures("005930")` 이 자연스러운 호출이다.
- 실패 시나리오:
  - `get_disclosures("005930")` → `list("005930")` = `['0','0','5','9','3','0']` → `check_ticker('0')` 가 `ValueError: … got '0'` — 큰 소리로 실패하지만 원인을 알기 어렵다.
  - `get_disclosures("삼성전자")` → `['삼','성','전','자']` 네 개의 "이름" → 회사 목록 3.6MB 다운로드 후 `no listed company named '삼'` 오류.
  - `get_news(tickers="005930")` → `{'0','5','9','3'}` → 항상 `[]` (조용한 0건).
  - `search_news("삼성전자", tickers="005930")` → 모든 기사의 `tickers` 가 `['0','5','9','3', …]` 로 **틀린 종목코드**가 붙는다. 이 값이 다운스트림(알림·집계)에 그대로 흘러간다.
- 제안: 입구에서 문자열을 리스트 하나로 감싼다(`feeds` 는 이미 그렇게 한다, `:59`).

```python
# before
wanted = set(tickers or [])
# after
if isinstance(tickers, str):
    tickers = [tickers]
wanted = set(tickers or [])
```

  `get_disclosures`(`:122`)와 `search_news`(`:90` 전)에도 같은 두 줄을 넣는다.
- 확신도: CONFIRMED.

### L-1 (Low) — 도는 루프 안에서 부르면 그 루프를 통째로 멈춘다

- 위치: `src/krx_news_client/easy.py:34-35`
- 문제: 스레드 경로는 Jupyter 를 위한 것이지만 `async def` 안(웹 서버 핸들러, 봇)에서 불러도 조용히 동작하며 루프 스레드를 `.result()` 로 블록한다. Ctrl+C 도 작업 스레드가 끝날 때까지 먹지 않는다(`with` 의 `shutdown(wait=True)`).
- 실패 시나리오: FastAPI 핸들러에서 `get_disclosures(["삼성전자"], days=3660)` 를 부르면 수십 번의 DART 호출이 끝날 때까지(수십 초) 그 워커의 모든 요청이 멈춘다. 오류도 경고도 없다.
- 제안: 동작은 유지하되 docstring 과 README 에 "async 코드에서는 비동기 클래스를 쓸 것"을 적고, 루프 경로에서 한 번 경고를 남긴다.

```python
# before
with ThreadPoolExecutor(max_workers=1) as pool:
    return pool.submit(asyncio.run, coro).result()
# after
warnings.warn(
    "krx_news_client sync helpers block the running event loop; "
    "use the async scrapers inside async code", RuntimeWarning, stacklevel=3,
)
with ThreadPoolExecutor(max_workers=1) as pool:
    return pool.submit(asyncio.run, coro).result()
```

  (Jupyter 에서는 경고가 소음이 될 수 있으므로 `IPython` 감지 후에만 생략하는 식의 조정이 필요하다.)
- 확신도: CONFIRMED (블록 자체는 설계상 불가피 — 소견은 알림 부재에 대한 것이다).

### L-2 (Low) — `find_company` 가 형식 오류도 회사 목록을 받은 뒤에 알린다

- 위치: `src/krx_news_client/easy.py:155`
- 문제: `queries.recent_disclosures` 는 "오타는 요청 전에"(`queries.py:93`) 원칙을 지키지만, `find_company` 는 `resolve` 안의 `check_ticker` 까지 가야 오류가 난다.
- 실패 시나리오: 캐시가 빈 프로세스에서 `find_company("5930")` → `corpCode.xml` 3.6MB 다운로드(DART 호출 1건) 후 `ValueError`. 키가 없으면 형식 오류 대신 "DART API key not configured" 가 먼저 나와 원인이 가려진다.
- 제안:

```python
# before
async def fetch() -> Company:
    async with _dart(api_key) as dart:
        return (await load_companies(dart)).resolve(name_or_code)
# after
check_ticker(name_or_code)  # companies.check_ticker, 요청 전에
async def fetch() -> Company:
    async with _dart(api_key) as dart:
        return (await load_companies(dart)).resolve(name_or_code)
```

- 확신도: CONFIRMED.

### Nit

- `src/krx_news_client/easy.py:67` — `get_news(limit=…)` 를 검증하지 않는다. `limit=-1` 이면 마지막 기사 하나를 뺀 전부를 돌려준다. `queries.recent_disclosures` 처럼 `limit < 1` 이면 `ValueError` 로 맞추면 된다. CONFIRMED.
- `src/krx_news_client/easy.py:110-111` — docstring 에 7·10·3660 이 하드코딩돼 있다. `queries` 의 상수를 바꿀 때 함께 고쳐야 한다. CONFIRMED.

### 확인했고 문제없는 것

- `_run` 의 스레드 안전성: 스크레이퍼·httpx 클라이언트를 코루틴 안에서 만들어 루프 간 공유가 없다. 작업 스레드는 `asyncio.run` 으로 자기 루프를 만들고 닫는다. 공유되는 모듈 상태는 `companies._cache`(원자적 dict 연산, 불변 디렉터리)와 로거 필터 설치(멱등)뿐이다.
- 예외 전달: `Future.result()` 가 원래 예외를 다시 올리므로 `except ValueError` 같은 호출부 코드가 양쪽 경로에서 똑같이 동작한다(`tests/test_easy.py::test_get_news_inside_running_loop` 는 성공 경로, 키 없음 오류는 동기 경로에서만 확인됨).
- 자원 정리: 모든 공개 함수가 `async with` 로 스크레이퍼를 닫아, 루프가 닫히기 전에 httpx 클라이언트가 같은 루프에서 `aclose` 된다(`base.py:104-109`).
- `get_news` 가 `strict=True` 라 피드 실패를 빈 리스트로 뭉개지 않는다(`:64`).
- 시간대: 이 모듈은 시각을 만들지 않고, 소스 모듈이 만든 KST tz 값을 그대로 돌려준다.

## 8. 테스트 커버리지

| 동작 | 테스트 |
|---|---|
| `get_news` 동기 경로, 최신순 | `tests/test_easy.py::test_get_news_without_await` |
| `get_news` 종목 필터·`limit` | `tests/test_easy.py::test_get_news_filters_tickers_and_limits` |
| `get_news` 피드 이름 문자열 하나, 모르는 피드 | `tests/test_easy.py::test_get_news_accepts_one_feed_name` |
| `_run` 스레드 경로(도는 루프 안) | `tests/test_easy.py::test_get_news_inside_running_loop`, `tests/test_readme_gallery.py::test_quick_start_runs` (async 테스트 안에서 실행) |
| `get_disclosures` 정정 기본 제외·포함 | `tests/test_easy.py::test_get_disclosures_skips_corrections_by_default` |
| `get_disclosures` 키워드·전 종목 | `tests/test_easy.py::test_get_disclosures_keyword_and_all_tickers` |
| `api_key` 인자 | `tests/test_easy.py::test_get_disclosures_takes_api_key_argument` |
| 키 없음 → 발급처 안내 `ValueError` | `tests/test_easy.py::test_get_disclosures_without_key_explains_how_to_get_one` |
| `read_disclosure` | `tests/test_easy.py::test_read_disclosure_returns_text` |
| `search_news` `limit`·`tickers` | `tests/test_easy.py::test_search_news_with_limit` |
| `find_company` | `tests/test_companies.py::test_find_company` |
| `get_disclosures` 회사명 | `tests/test_companies.py::test_get_disclosures_by_name` |
| README DataFrame 조각(동기 함수 + `to_dataframe`) | `tests/test_readme_gallery.py::test_readme_dataframe_snippet_runs` |

테스트가 없는 분기:

1. 스레드 경로에서의 **예외** 전달(예: async 테스트 안에서 `get_news("stocks")` 가 `ValueError`).
2. `get_news(tickers=["A101000"])`·`tickers="101000"` (M-1·M-2) — 지금은 조용히 `[]`.
3. `get_disclosures("005930")` 문자열 입력(M-2).
4. `find_company` 실패 경로(없는 이름, 형식 오류, 키 없음).
5. `search_news` 의 `since`, 네이버 키 없음.
6. `read_disclosure` 의 `ValueError`(형식, 문서 없음).
7. `get_news` 의 `strict=True` 로 피드 실패가 예외가 되는지.
