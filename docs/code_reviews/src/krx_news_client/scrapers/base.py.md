# src/krx_news_client/scrapers/base.py

기준 커밋: ed3ccab

> 이 문서의 `path:line` 은 모두 위 커밋 기준이다. 파일은 211줄이다.

## 2. 역할

모든 소스 스크레이퍼(DART·토스·연합뉴스·네이버)가 상속하는 추상 기반 클래스 `BaseScraper` 와, 그 주변의 공용 상수·함수를 둔 모듈이다. 맡는 일은 다섯 가지다.

1. **HTTP 클라이언트 수명 관리** — 이벤트 루프마다 하나의 `httpx.AsyncClient` 를 만들고 닫는다(`base.py:82-109`). 루프가 바뀌면 클라이언트를 새로 만든다(2026-09-14 scalp-it 결측 사고의 수정, `base.py:83-91` docstring, `CHANGELOG.md:174-175`).
2. **요청 간격(throttle)** — 인스턴스별로 `min_delay`~`max_delay` 사이 무작위 지연을 둔다(`base.py:111-116`).
3. **재시도** — 429·5xx 와 전송 오류(`httpx.RequestError`)만 지수 백오프로 재시도하고, 그 밖의 4xx 는 곧바로 올린다(`base.py:56-58`, `base.py:124-156`).
4. **비밀값 가리기** — 올리는 httpx 예외의 메시지에서 `crtfc_key=…` 를 `***` 로 바꾼다(`base.py:136`, `base.py:147`, 구현은 `redact.py:56-69`).
5. **모델 조립 도우미** — `NewsArticle`·`Disclosure` 를 같은 규칙(ID = `source:md5(url)[:12]`, 시각 기본값 = 지금 KST)으로 만든다(`base.py:51-53`, `base.py:165-211`).

### 이 모듈을 import 하는 곳

| 위치 | 가져가는 것 | 쓰임 |
|---|---|---|
| `src/krx_news_client/__init__.py:24` | `BaseScraper` | 공개 API 재노출(`__all__` 에 `"BaseScraper"`, `__init__.py:47`) |
| `src/krx_news_client/scrapers/dart.py:26` | `BaseScraper` | `DartScraper(BaseScraper)` (`dart.py:131`). `min_delay`/`max_delay` 를 0 으로 덮어쓴다(`dart.py:143-144`) |
| `src/krx_news_client/scrapers/toss.py:13` | `BaseScraper` | `TossScraper(BaseScraper)` (`toss.py:161`). `_request` 를 덮어써 400 `invalid-client-state` 를 `TossBlockedError` 로 바꾼다(`toss.py:168-175`). `fetch_post` 사용(`toss.py:207`) |
| `src/krx_news_client/scrapers/yonhap.py:30` | `LIBRARY_USER_AGENT`, `BaseScraper` | `YonhapScraper(BaseScraper)` (`yonhap.py:79`). `default_headers = {"User-Agent": LIBRARY_USER_AGENT}` (`yonhap.py:91`) |
| `src/krx_news_client/scrapers/naver.py:35` | `LIBRARY_USER_AGENT`, `BaseScraper` | `NaverNewsScraper(BaseScraper)` (`naver.py:89`). 지연 0.1초 고정(`naver.py:100-101`), 정직한 UA(`naver.py:102`), 요청별 `headers=` 로 키 전송(`naver.py:148-155`) |
| `src/krx_news_client/redact.py:35` | (로거 이름 문자열) | `"krx_news_client.scrapers.base"` 로거에 `SecretMaskingFilter` 를 건다 — `base.py:22` 의 `logger` 가 대상이다 |
| `tests/conftest.py:16`, `tests/test_scrapers.py:8`, `tests/test_cli_mcp.py:16`, `tests/test_news_sources.py:32`, `tests/test_doctor.py:86` | `BaseScraper`, `make_article_id` | 지연·재시도 횟수 monkeypatch, 단위 테스트 |

### 이 모듈이 import 하는 것

- 표준 라이브러리: `asyncio`(`base.py:3`), `hashlib`(`base.py:4`), `logging`(`base.py:5`), `random`(`base.py:6`), `time`(`base.py:7`), `ABC`/`abstractmethod`(`base.py:8`), `datetime`(`base.py:9`).
- `httpx`(`base.py:11`).
- `krx_news_client.models.schemas` 의 `KST`, `Disclosure`, `NewsArticle`, `NewsCategory`, `NewsSource`(`base.py:13-19`).
- `krx_news_client.redact.scrub_exception`(`base.py:20`).

## 3. 공개 인터페이스

| 이름 | 종류 | 시그니처 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| `logger` | 모듈 변수 | `logging.getLogger(__name__)` (`base.py:22`) | — | — | 이름 `krx_news_client.scrapers.base`. `DartScraper` 생성 시 마스킹 필터가 걸린다(`redact.py:35`) |
| `USER_AGENTS` | 모듈 상수 `list[str]` | `base.py:24-42` | — | — | 브라우저 UA 5종(Win/Mac/Linux Chrome 125, Firefox 126, Safari 17.5). `get_client` 가 클라이언트 생성 시 하나 고른다 |
| `LIBRARY_USER_AGENT` | 모듈 상수 `str` | `base.py:46-48` | — | — | `"krx-news-client (+https://github.com/younghwan91/krx-news-client)"`. 연합뉴스·네이버가 `default_headers` 로 쓴다 |
| `make_article_id` | 함수 | `make_article_id(source: str, url: str) -> str` (`base.py:51-53`) | `"<source>:<md5(url) 앞 12 hex>"` | 없음(FIPS 모드 예외 가능성은 §7) | **소비자의 중복 제거·저장 키**다. 바꾸면 기존 적재 데이터와 ID 가 어긋난다 |
| `_is_retryable_status` | 비공개 함수 | `(status_code: int) -> bool` (`base.py:56-58`) | `status == 429 or status >= 500` | 없음 | |
| `BaseScraper` | 추상 클래스 | `class BaseScraper(ABC)` (`base.py:61`) | — | 인스턴스화 시 `TypeError`(추상 메서드 `scrape_news` 미구현이면) | |
| `BaseScraper.source` | 클래스 속성(선언만) | `source: NewsSource` (`base.py:62`) | — | 하위 클래스가 안 넣으면 `_request` 의 로그(`base.py:143`, `base.py:152`)·`_make_*` 에서 `AttributeError` | 하위 클래스 필수 |
| `BaseScraper.base_url` | 클래스 속성(선언만) | `base_url: str` (`base.py:63`) | — | — | 이 파일 안에서는 쓰지 않는다. 하위 클래스가 URL 조립에 쓴다(예: `dart.py:228`) |
| `BaseScraper.min_delay` | 조정용 클래스 속성 | `float = 0.5` (`base.py:64`) | — | — | 덮어쓰기: DART 0.0(`dart.py:143`), 토스 0.5(`toss.py:164`), 연합 0.5(`yonhap.py:88`), 네이버 0.1(`naver.py:100`) |
| `BaseScraper.max_delay` | 조정용 클래스 속성 | `float = 2.0` (`base.py:65`) | — | — | DART 0.0(`dart.py:144`), 토스 1.5(`toss.py:165`), 연합 1.0(`yonhap.py:89`), 네이버 0.1(`naver.py:101`) |
| `BaseScraper.timeout` | 조정용 클래스 속성 | `float = 15.0` (`base.py:66`) | — | — | `httpx.AsyncClient(timeout=…)` 로 넘어간다(`base.py:97`). httpx 에서 이 값은 connect/read/write/pool 각각의 한도이지 전체 요청 시간이 아니다. 클라이언트를 **만들 때** 읽으므로 바꾼 뒤에는 새 클라이언트가 생겨야 적용된다 |
| `BaseScraper.max_retries` | 조정용 클래스 속성 | `int = 3` (`base.py:67`) | — | — | 이름과 달리 **총 시도 횟수**다(`range(1, max_retries + 1)`, `base.py:128`). 3 이면 첫 시도 + 재시도 2번. 0 이하면 요청 없이 `RuntimeError`(§7 L-1) |
| `BaseScraper.default_headers` | 조정용 클래스 속성 | `dict[str, str] = {}` (`base.py:69`) | — | — | 무작위 UA 뒤에 펼쳐지므로(`base.py:99`) 같은 키(`User-Agent`)를 넣으면 이긴다. 토스 `Referer`(`toss.py:166`), 연합·네이버 UA(`yonhap.py:91`, `naver.py:102`) |
| `__init__` | 메서드 | `(self) -> None` (`base.py:71-74`) | — | — | `_client=None`, `_client_loop=None`, `_last_request_time=0` |
| `__aenter__` | 비동기 메서드 | `(self)` (`base.py:76-77`) | `self` | — | 클라이언트를 미리 만들지 않는다(첫 요청 때 만든다) |
| `__aexit__` | 비동기 메서드 | `(self, *exc_info) -> None` (`base.py:79-80`) | `None`(예외를 삼키지 않는다) | `close()` 가 올리는 것 | |
| `get_client` | 비동기 메서드 | `(self) -> httpx.AsyncClient` (`base.py:82-102`) | 현재 루프에 묶인 클라이언트 | 루프 밖에서 부르면 `RuntimeError`(`asyncio.get_running_loop`, `base.py:92`) | 공개 메서드다(밑줄 없음) |
| `close` | 비동기 메서드 | `(self) -> None` (`base.py:104-109`) | `None` | `aclose()` 의 예외 | 다른 루프의 클라이언트는 닫지 않고 버린다 |
| `_throttle` | 비공개 비동기 메서드 | `(self) -> None` (`base.py:111-116`) | `None` | — | |
| `fetch` | 비동기 메서드 | `(self, url: str, **kwargs) -> httpx.Response` (`base.py:118-119`) | 2xx 응답 | `httpx.HTTPStatusError`, `httpx.RequestError`(둘 다 키 가림), `RuntimeError` | `kwargs` 는 `httpx.AsyncClient.request` 로 그대로(`params`, `headers`, `json` …) |
| `fetch_post` | 비동기 메서드 | `(self, url: str, **kwargs) -> httpx.Response` (`base.py:121-122`) | 2xx 응답 | 위와 같음 | 토스 대시보드만 쓴다(`toss.py:207`) |
| `_request` | 비공개 비동기 메서드(오버라이드 지점) | `(self, method: str, url: str, **kwargs) -> httpx.Response` (`base.py:124-156`) | 2xx 응답 | 위와 같음 | 토스가 덮어쓴다(`toss.py:168-175`) |
| `scrape_news` | 추상 비동기 메서드 | `(self) -> list[NewsArticle]` (`base.py:158-160`) | — | — | 하위 클래스마다 시그니처를 넓힌다(연합 `feeds, strict`, 네이버 `queries, limit`, 토스 `strict`) |
| `scrape_disclosures` | 비동기 메서드 | `(self) -> list[Disclosure]` (`base.py:162-163`) | 항상 `[]` | — | DART 만 덮어쓴다(`dart.py:367-461`) |
| `_make_article` | 보호 메서드 | `(self, title, url, category, content="", summary="", tickers=None, author="", published_at=None, **extra) -> NewsArticle` (`base.py:165-189`) | `NewsArticle` | `pydantic.ValidationError`(타입 불일치), `TypeError`(extra 에 `id`·`source` 등 중복 키) | |
| `_make_disclosure` | 보호 메서드 | `(self, title, url, company, ticker, disclosure_type="", published_at=None, **extra) -> Disclosure` (`base.py:191-211`) | `Disclosure` | 위와 같음 | DART 만 쓴다(`dart.py:445-457`) |

## 4. 데이터 흐름

### 4.1 `fetch` / `fetch_post` → `_request`

```mermaid
sequenceDiagram
    participant C as 하위 스크레이퍼
    participant B as BaseScraper._request
    participant H as httpx.AsyncClient
    participant S as 원격 서버
    C->>B: fetch(url, params=…, headers=…)
    B->>B: get_client() (루프 확인·생성)
    B->>B: _throttle() (한 번만)
    loop attempt = 1..max_retries
        B->>H: client.request(method, url, **kwargs)
        H->>S: HTTP
        S-->>H: 응답
        H-->>B: resp
        alt 2xx
            B-->>C: resp
        else HTTPStatusError
            B->>B: scrub_exception(e)
            alt 재시도 불가 상태 또는 마지막 시도
                B-->>C: raise e
            else 429 / 5xx
                B->>B: warning 로그, sleep(429: min(60, 2^a·5) / 5xx: 2^a)
            end
        else RequestError
            B->>B: scrub_exception(e)
            alt 마지막 시도
                B-->>C: raise e
            else
                B->>B: warning 로그(e 포함), sleep(2^a)
            end
        end
    end
    B-->>C: RuntimeError (max_retries ≤ 0 일 때만 도달)
```

단계별:

1. `fetch` 는 `"GET"`(`base.py:119`), `fetch_post` 는 `"POST"`(`base.py:122`) 로 `_request` 를 부른다. 이 파일에는 엔드포인트·인증이 없다. 인증은 하위 클래스가 kwargs 로 싣는다 — DART 는 쿼리 `crtfc_key`(`dart.py:216`, `dart.py:321`), 네이버는 헤더 `X-Naver-Client-Id`/`X-Naver-Client-Secret`(`naver.py:151-154`).
2. `get_client()` 로 클라이언트를 얻는다(`base.py:125`). 클라이언트 설정: `timeout=self.timeout`(15초), `follow_redirects=True`, 헤더 `{"User-Agent": random.choice(USER_AGENTS), **self.default_headers}`(`base.py:96-100`). UA 는 **클라이언트를 만들 때 한 번** 고른다 — 요청마다 바뀌지 않는다.
3. `_throttle()` 을 **요청 한 번(재시도 묶음)당 한 번** 부른다(`base.py:126`). 재시도 사이에는 throttle 이 아니라 백오프 sleep 만 있다.
4. 시도 루프(`base.py:128-154`):
   - `client.request(method, url, **kwargs)`(`base.py:130`) → `resp.raise_for_status()`(`base.py:131`) → 2xx 면 반환(`base.py:132`).
   - `httpx.HTTPStatusError`(`base.py:133`): 먼저 `scrub_exception(e)` 로 `e.args` 의 `crtfc_key=` 값을 가린다(`base.py:136`). 상태가 재시도 대상이 아니거나 마지막 시도면 그 예외를 그대로 올린다(`base.py:138-139`). 아니면 대기 `wait = min(60, 2**attempt * 5)`(429) 또는 `2**attempt`(5xx)(`base.py:140`), 경고 로그(`base.py:141-144`), `asyncio.sleep(wait)`(`base.py:145`).
   - `httpx.RequestError`(`base.py:146`): `scrub_exception(e)`(`base.py:147`), 마지막 시도면 올림(`base.py:148-149`), 아니면 경고 로그에 `e` 문자열을 싣고(`base.py:150-153`) `2**attempt` 초 대기(`base.py:154`).
5. 루프가 한 번도 돌지 않았을 때만 `RuntimeError(f"Failed after {max_retries} retries")`(`base.py:156`).

기본값(`max_retries=3`)에서의 대기 시간표:

| 원인 | 1차 실패 후 | 2차 실패 후 | 3차 실패 | 총 대기 |
|---|---|---|---|---|
| 429 | 10초 | 20초 | 예외 | 30초 |
| 5xx | 2초 | 4초 | 예외 | 6초 |
| `RequestError`(연결·타임아웃 등) | 2초 | 4초 | 예외 | 6초 |
| 그 밖의 4xx(400·401·403·404 …) | 즉시 예외 | — | — | 0초 |

`min(60, …)` 상한은 `max_retries` 를 4 이상으로 올렸을 때만 의미가 있다(attempt 4 → 80 → 60).

### 4.2 `get_client` 의 루프 판단

```mermaid
flowchart TD
    A[get_running_loop] --> B{_client 있음 AND _client_loop is not loop?}
    B -- 예 --> C[_client = None<br/>옛 클라이언트는 닫지 않고 버림]
    B -- 아니오 --> D
    C --> D{_client is None OR is_closed?}
    D -- 예 --> E[새 AsyncClient 생성<br/>_client_loop = loop]
    D -- 아니오 --> F[기존 클라이언트]
    E --> F
```

- `asyncio.run` 을 같은 스크레이퍼로 두 번 부르면 두 번째 루프에서 `_client_loop is not loop` 가 참이 되어 새 클라이언트가 생긴다(`base.py:93-101`). 이게 0.4.0 수정이다(`CHANGELOG.md:174-175`).
- 옛 클라이언트는 `aclose()` 하지 않는다. 죽은 루프에서는 닫을 수 없기 때문이다(`base.py:89-90`).

### 4.3 `_make_article` / `_make_disclosure` 필드 매핑

`_make_article`(`base.py:177-189`):

| 인자 | `NewsArticle` 필드 | 변환 |
|---|---|---|
| `self.source.value`, `url` | `id` | `make_article_id(source.value, url)` = `"<source>:" + md5(url.encode()).hexdigest()[:12]`(`base.py:178`, `base.py:51-53`) |
| `self.source` | `source` | 그대로(`base.py:179`) |
| `category` | `category` | 그대로(`base.py:180`) |
| `title`, `url`, `content`, `summary`, `author` | 같은 이름 | 그대로(`base.py:181-184`, `base.py:186`). 다듬기(strip)는 호출부 몫 |
| `tickers` | `tickers` | `tickers or []`(`base.py:185`) — `None`·빈 리스트 모두 `[]` |
| `published_at` | `published_at` | `published_at or datetime.now(tz=KST)`(`base.py:187`). **값이 없으면 수집 시각으로 채운다**(§7 L-2) |
| — | `collected_at` | 모델 기본값 `_now_kst()`(`schemas.py:65`, `schemas.py:15-22`) |
| `**extra` | `news_id`·`news_type`·`nation`·`sentiment`·`original_url` 등 | 그대로 펼침(`base.py:188`). 모델에 없는 키는 pydantic 기본 설정상 **조용히 버려진다**(§7 N-1) |

`_make_disclosure`(`base.py:201-211`):

| 인자 | `Disclosure` 필드 | 변환 |
|---|---|---|
| `self.source.value`, `url` | `id` | `make_article_id(…)`(`base.py:202`) |
| `self.source` | `source` | (`base.py:203`) |
| `title`, `url`, `company`, `ticker`, `disclosure_type` | 같은 이름 | 그대로(`base.py:204-208`) |
| `published_at` | `published_at` | `published_at or datetime.now(tz=KST)`(`base.py:209`) |
| `**extra` | `rcept_no`·`corp_code`·`corp_cls`·`rm`·`is_correction` | 그대로(`base.py:210`). DART 호출부: `dart.py:452-456` |

시간대: 기본값은 언제나 tz 가 붙은 KST(`ZoneInfo("Asia/Seoul")`, `schemas.py:9`)다. 호출부가 naive datetime 을 넘기면 그대로 저장된다 — tz 를 붙이는 책임은 호출부에 있다(토스 `toss.py:463-478`, 연합 `yonhap.py:66-76`, 네이버 `naver.py:77-86`, DART `dart.py:438`). 9시간 밀림 사고(`CLAUDE.md:19-20`, `toss.py:17-21`) 때문에 모든 호출부가 tz 를 붙인다.

ID 가 의존하는 URL(바꾸면 소비자의 dedup 키가 깨진다):

| 소스 | `url` 출처 |
|---|---|
| DART | `DETAIL_URL.format(rcept_no=…)`(`dart.py:30`, `dart.py:431`) |
| 토스 | `build_article_url(news_id)`(`toss.py:110-117`) |
| 연합뉴스 | RSS `link` 또는 `guid`(`yonhap.py:143`) |
| 네이버 | `link` 또는 `originallink`(`naver.py:232`) |

## 5. 함수·클래스별 상세

### 5.1 모듈 상단(`base.py:1-48`)

- `from __future__ import annotations`(`base.py:1`) — 주석을 실행 시 평가하지 않고 문자열로 둔다. 패키지는 Python 3.11 이상이라(`pyproject.toml:7`) `X | None` 표기 자체는 이것 없이도 되지만, 레포의 모든 모듈이 같은 머리말을 쓴다.
- `logger`(`base.py:22`) — 이 파일에서 쓰는 곳은 재시도 경고 두 곳뿐이다(`base.py:141-144`, `base.py:150-153`).
- `USER_AGENTS`(`base.py:24-42`) — 다섯 개의 브라우저 UA. 토스(비공식 API)를 위해 있던 것이다. `default_headers` 로 UA 를 덮지 않는 DART·토스는 이 중 하나를 보낸다.
- `LIBRARY_USER_AGENT`(`base.py:46-48`) — 주석대로 "공식·공개 소스(네이버 API·연합뉴스 RSS)용 정직한 UA"다. DART 는 공식 API 인데 이 UA 를 쓰지 않는다(§7 N-6).

### 5.2 `make_article_id(source, url)` — `base.py:51-53`

- `hashlib.md5(url.encode()).hexdigest()[:12]` — URL 을 UTF-8 로 인코딩해 MD5 앞 48비트(12 hex)를 쓴다. 암호용이 아니라 안정적 축약이다.
- 반환 `f"{source}:{url_hash}"`. 같은 (source, url) 이면 프로세스·버전이 달라도 같은 값이다 — 소비자(quant-airflow 적재, `Deduplicator.default_key`, `dedup.py:20-24`)가 이 성질에 기댄다.
- 경계: 빈 URL 도 해시된다(`d41d8cd98f00` 접두). `source` 에 콜론이 있어도 검사하지 않는다(호출부는 항상 `NewsSource.value`).
- 충돌: 48비트라 생일 문제 근사(`n²/2^49`)로 같은 소스 안에서 약 240만 건이면 충돌 확률 1%, 약 2천만 건이면 50% 다. 연합·네이버·토스는 폴링 스냅샷이라 지금 규모에서는 문제되지 않는다. DART 10년 백필(수백만 건)을 `id` 로만 중복 제거하면 드물게 서로 다른 공시가 합쳐질 수 있지만, `Deduplicator` 기본 키는 공시에 `rcept_no` 를 써서(`dedup.py:22-23`) 이 위험을 비켜 간다.

### 5.3 `_is_retryable_status(status_code)` — `base.py:56-58`

- `429` 또는 `>= 500` 이면 `True`. 400·401·403·404 등은 `False`(docstring: "다시 보내도 같은 답").
- 토스의 400 `invalid-client-state` 가 재시도되지 않는 근거다(`tests/test_news_sources.py::TestTossBlocked::test_company_news_raises_blocked` 가 요청 1건을 확인).

### 5.4 `class BaseScraper(ABC)` — `base.py:61-211`

#### 클래스 속성 — `base.py:62-69`

§3 표 참고. 모두 클래스 속성이라 테스트는 `monkeypatch.setattr(cls, "min_delay", 0)` 처럼 **클래스**에 건다(`tests/conftest.py:90-92`, `tests/test_cli_mcp.py:49-51`, `tests/test_news_sources.py:43-45`). 하위 클래스가 자기 값으로 덮어쓰면 `BaseScraper` 에 건 패치는 그 하위 클래스에 효과가 없다 — 그래서 테스트가 하위 클래스마다 따로 건다. `DartScraper` 는 이미 0 이라 패치 목록에 없다.

`default_headers: dict[str, str] = {}`(`base.py:69`)는 가변 객체를 클래스 속성으로 둔 것이다. 지금 이 dict 를 제자리에서 바꾸는 코드는 없다(하위 클래스는 새 dict 를 대입한다, `toss.py:166`, `yonhap.py:91`, `naver.py:102`). §7 N-5.

#### `__init__(self)` — `base.py:71-74`

- 상태 세 개를 초기화한다: `_client`(현재 클라이언트), `_client_loop`(그 클라이언트를 만든 루프), `_last_request_time`(마지막 요청 시작 시각, `time.monotonic()` 기준, 처음엔 0).
- 0 으로 두므로 첫 요청은 `elapsed` 가 매우 커서 throttle 대기가 없다.
- 하위 클래스는 `super().__init__()` 를 부른다(`dart.py:152`, `naver.py:105`). 토스·연합은 `__init__` 를 정의하지 않는다.

#### `__aenter__` / `__aexit__` — `base.py:76-80`

- `__aenter__` 는 `self` 만 돌려준다. 반환 타입 주석이 없어 mypy 에서는 `async with DartScraper(k) as d:` 의 `d` 가 `Any` 로 추론된다(§7 N-4).
- `__aexit__` 는 `close()` 를 기다린다. 반환값 `None` 이라 본문 예외는 그대로 전파된다.

#### `get_client(self)` — `base.py:82-102`

- `asyncio.get_running_loop()`(`base.py:92`) — 실행 중인 루프가 없으면 `RuntimeError`. 이 메서드는 `async` 라 정상 경로에서는 항상 루프 안이다.
- 분기 1(`base.py:93-94`): 클라이언트가 있는데 다른 루프의 것이면 참조만 버린다. 닫지 않는다 — 죽은 루프에서 `aclose` 를 부르면 `RuntimeError: Event loop is closed` 가 나기 때문이다(`base.py:85-90`).
- 분기 2(`base.py:95-101`): 클라이언트가 없거나 닫혀 있으면 새로 만들고 루프를 기록한다.
- 부작용: 새 클라이언트가 생길 때마다 UA 가 새로 뽑힌다. `timeout`·`default_headers` 도 이 시점의 값을 읽는다.
- 경계: 두 스레드가 각자의 루프에서 **같은 인스턴스**를 번갈아 쓰면, 호출마다 루프가 바뀌어 클라이언트가 매번 새로 만들어지고 옛 클라이언트(아직 살아 있는 루프의 것)는 닫히지 않는다(§7 N-3). `easy._run` 은 호출마다 새 스크레이퍼를 만들므로 해당하지 않는다(`easy.py:62-64`, `easy.py:118-119`).

#### `close(self)` — `base.py:104-109`

- 클라이언트가 있고 닫히지 않았으며 **지금 루프가 만든 것일 때만** `aclose()`(`base.py:105-107`).
- 어느 경우든 `_client`·`_client_loop` 를 `None` 으로 비운다(`base.py:108-109`). 다시 쓰면 새 클라이언트가 생긴다 — 즉 `close()` 뒤에도 인스턴스는 재사용 가능하다.
- `_last_request_time` 은 비우지 않는다. 다시 쓸 때 throttle 은 이어진다.
- 여러 번 불러도 안전하다(멱등).

#### `_throttle(self)` — `base.py:111-116`

- `elapsed = monotonic() - _last_request_time`(`base.py:112`), `delay = uniform(min_delay, max_delay)`(`base.py:113`). `elapsed < delay` 면 그 차이만큼 잔다(`base.py:114-115`). 그리고 **요청을 보내기 전에** `_last_request_time` 을 지금으로 갱신한다(`base.py:116`). 따라서 간격은 "요청 시작 ~ 다음 요청 시작" 기준이다.
- `min_delay == max_delay == 0`(DART)이면 `delay = 0` 이라 자지 않지만 시각은 갱신한다.
- `min_delay > max_delay` 여도 `random.uniform` 은 두 값 사이를 돌려주므로 오류가 아니다.
- 동시성: 한 인스턴스에서 코루틴 둘이 동시에 `_throttle` 에 들어오면 둘 다 같은 옛 `_last_request_time` 을 보고 비슷한 시간만큼 자고 거의 동시에 요청한다. 잠금이 없다(§7 L-3).

#### `fetch` / `fetch_post` — `base.py:118-122`

- 얇은 래퍼다. 하위 클래스가 `_request` 를 덮어쓰면(토스) 두 메서드 모두 그 경로를 탄다.

#### `_request(self, method, url, **kwargs)` — `base.py:124-156`

§4.1 참고. 추가 사항:

- `scrub_exception` 은 예외 객체의 `args` 를 제자리에서 바꾸고, `__cause__`/`__context__` 사슬도 따라간다(`redact.py:62-68`). 타입·`request`·`response` 속성은 그대로라 호출부의 `except httpx.HTTPStatusError` 와 `e.response.status_code` 가 그대로 동작한다(`tests/test_dart_extras.py::TestKeyNeverLogged::test_http_status_error_message_masks_key`).
- 재시도 경고 로그: 상태 오류는 메서드·상태·시도 번호만 찍고 URL 은 찍지 않는다(`base.py:141-144`). 전송 오류는 `e` 의 문자열을 찍는데, 이미 가린 뒤다(`base.py:147`, `base.py:150-153`). 게다가 이 로거에는 `DartScraper` 생성 시 `SecretMaskingFilter` 가 걸린다(`redact.py:35`, `dart.py:156`).
- 로그 문구 `"retry %d/%d"` 의 분모는 `max_retries`(총 시도 수)다. 기본값에서 "retry 1/3", "retry 2/3" 이 찍히고 세 번째는 재시도 없이 예외가 난다.
- `httpx.HTTPStatusError`·`httpx.RequestError` 외의 예외(`httpx.InvalidURL`, `httpx.StreamError` 계열, `asyncio.CancelledError` 등)는 잡지 않고 가리지도 않은 채 그대로 나간다.
- POST 도 같은 규칙으로 재시도한다. 지금 POST 를 쓰는 곳은 토스 대시보드 조회(멱등)뿐이다(`toss.py:207-209`).
- 응답 본문은 `client.request` 가 다 읽은 뒤 돌려준다(스트리밍 아님). 그래서 `raise_for_status()` 뒤 `e.response.json()` 을 읽을 수 있다(토스 `toss.py:98-104`, 네이버 `naver.py:250-261`).

#### `scrape_news(self)` — `base.py:158-160`

- `@abstractmethod`. 구현이 없는 하위 클래스는 인스턴스화할 수 없다. DART 는 빈 리스트를 돌려주는 구현을 둔다(`dart.py:189-190`).

#### `scrape_disclosures(self)` — `base.py:162-163`

- 기본 구현은 `[]`. 공시가 없는 소스(토스·연합·네이버)는 이걸 그대로 쓴다. 이 빈 리스트는 "공시 소스가 아님"이라는 뜻이고 오류 신호가 아니다.

#### `_make_article(...)` — `base.py:165-189`, `_make_disclosure(...)` — `base.py:191-211`

§4.3 참고. 경계:

- `**extra` 에 `id`·`source`·`title` 처럼 명시 인자와 겹치는 키가 들어오면 파이썬이 `TypeError: got multiple values for keyword argument` 를 낸다. 지금 호출부에는 없다.
- `**extra` 에 모델에 없는 키(오타)가 들어오면 오류 없이 버려진다(§7 N-1).
- `published_at` 이 `None`(또는 다른 falsy 값)이면 지금 KST 로 채운다. 토스 대시보드 `_parse_item` 은 `createdAt` 이 없거나 형식이 틀려 `_parse_date` 가 `None` 을 주면 이 기본값을 받는다(`toss.py:232`, `toss.py:470-475`). 연합·네이버·토스 종목뉴스는 `None` 이면 항목을 버린 뒤 부르므로 해당하지 않는다(`yonhap.py:145-146`, `naver.py:234-235`, `toss.py:435-436`).
- 타입 검증은 pydantic 이 한다. 예: `title=None` 이면 `ValidationError`.

## 6. 오류·예외 모델

| 예외 | 발생 지점 | 조건 | 호출부가 보는 것 |
|---|---|---|---|
| `httpx.HTTPStatusError` | `base.py:131` → `base.py:139` | 재시도 대상이 아닌 상태(429·5xx 외), 또는 429·5xx 가 `max_retries` 번 이어짐 | `str(e)` 의 URL 속 `crtfc_key` 는 `***`. `e.response`·`e.request` 는 원본. 토스에서는 400 `invalid-client-state` 가 `TossBlockedError` 로 바뀐다(`toss.py:172-175`) |
| `httpx.RequestError` 와 하위(`ConnectError`, `ReadTimeout`, `TooManyRedirects` …) | `base.py:130` → `base.py:149` | `max_retries` 번 연속 전송 실패 | 메시지 가림. 연결 문제·DNS·타임아웃 |
| `RuntimeError("Failed after N retries")` | `base.py:156` | `max_retries <= 0` 이라 루프가 한 번도 돌지 않음 | 요청이 전혀 나가지 않았다(§7 L-1) |
| `RuntimeError`(asyncio) | `base.py:92`, `base.py:106` | 루프 밖에서 직접 부름 | 정상 사용에서는 나지 않는다 |
| `pydantic.ValidationError` | `base.py:177`, `base.py:201` | 필드 타입 불일치 | 하위 클래스의 파싱 경로에서 그대로 전파 |
| `TypeError` | `base.py:177-188`, `base.py:201-210` | `**extra` 가 명시 인자와 겹침 | 프로그래밍 오류 |

삼키는 예외는 없다. 재시도 중의 예외만 로그 후 다음 시도로 넘어간다(`base.py:141-145`, `base.py:150-154`).

호출부별로 이 예외들이 어떻게 처리되는지:

- CLI 는 `httpx` 예외를 따로 잡지 않는다(`cli.py:399-409`) — 트레이스백으로 끝난다. DART 경로에서는 `scrape_disclosures` 가 대부분을 삼킨다(dart 문서 §6).
- `doctor` 는 `Exception` 으로 받아 한 줄로 보여 준다(`doctor.py:75-76`, `doctor.py:102-104`, `doctor.py:122-124`).

## 7. 리뷰 소견

설계상 제약(결함이 아님): 토스용 브라우저 UA·무작위 지연은 기존 동작이고 토스 차단을 우회하지 않는다는 방침(`CLAUDE.md:21-22`, `toss.py:74-80`)과 충돌하지 않는다. 라이브러리이지 서버가 아니므로 전역 rate limiter·캐시를 두지 않는 것도 의도다(`CLAUDE.md:15-17`).

### L-1 (Low) `max_retries` 가 실제로는 총 시도 수이고, 0 이면 요청 없이 `RuntimeError` — CONFIRMED

- 위치: `base.py:67`, `base.py:128`, `base.py:156`.
- 문제: `range(1, self.max_retries + 1)` 이라 `max_retries` 는 "재시도 횟수"가 아니라 "총 시도 횟수"다. "재시도를 끄려고" `max_retries = 0` 을 넣으면 루프가 비어 요청을 한 번도 보내지 않고 `RuntimeError("Failed after 0 retries")` 가 난다.
- 실패 시나리오: `scraper.max_retries = 0; await scraper.fetch(url)` → 네트워크 요청 0건, `RuntimeError`. DART `scrape_disclosures` 에서는 이 `RuntimeError` 가 관용 경로의 `except Exception`(`dart.py:417`)에 걸려 "page 1 실패"로 로그되고 `[]` 가 반환된다 — 키·네트워크 문제처럼 보이는 조용한 0건이다.
- 참고: 테스트는 `max_retries=1`(재시도 없음)을 올바르게 쓰고 있다(`tests/test_doctor.py:88`).
- 제안:

```python
# before
for attempt in range(1, self.max_retries + 1):
# after -- 최소 한 번은 보낸다. 의미(총 시도 수)는 docstring 에 적는다.
attempts = max(1, self.max_retries)
for attempt in range(1, attempts + 1):
```

그리고 `base.py:156` 의 `RuntimeError` 는 도달 불가능해지므로 지우거나 `AssertionError` 성격으로 남긴다.

### L-2 (Low) `published_at` 이 없으면 수집 시각으로 조용히 채운다 — CONFIRMED(토스 대시보드 경로)

- 위치: `base.py:187`, `base.py:209`.
- 문제: `published_at or datetime.now(tz=KST)` 는 원본 시각을 모를 때 "지금"을 지어낸다. 이 레포의 결과는 백테스트 입력이라 시각이 틀리면 안 된다는 방침(`CLAUDE.md:19-20`)과 어긋난다. 연합·네이버·토스 종목뉴스는 `None` 이면 항목을 버리지만, 토스 대시보드 `_parse_item`(`toss.py:232`)과 토스 상세(`toss.py:295`)는 `None` 을 그대로 넘긴다.
- 실패 시나리오: 토스 대시보드 항목의 `createdAt` 이 비거나 형식이 바뀌면(`_parse_date` 가 `None`, `toss.py:470-475`) 그 기사의 `published_at` 은 폴링 시각이 된다. 몇 시간 전 기사가 "방금" 기사로 적재된다. 지금은 토스가 막혀 있어(`toss.py:71-80`) 실제 피해는 없다.
- 제안: 기본값을 없애고 호출부가 정하게 한다.

```python
# before
published_at: datetime | None = None,
...
published_at=published_at or datetime.now(tz=KST),
# after
published_at: datetime,
...
published_at=published_at,
```

토스 `_parse_item` 은 종목뉴스처럼 `published_at is None` 이면 `None` 을 돌려 항목을 버리게 맞춘다. DART 는 이미 명시적으로 처리한다(`dart.py:439-440`, 별도 소견은 dart 문서).

### L-3 (Low) throttle 이 동시 호출에 안전하지 않다 — CONFIRMED(동시 사용 전제)

- 위치: `base.py:111-116`.
- 문제: `_last_request_time` 을 읽고 자고 갱신하는 사이에 잠금이 없다.
- 실패 시나리오: `YonhapScraper` 하나로 `await asyncio.gather(yna.fetch_feed("market"), yna.fetch_feed("economy"), yna.fetch_feed("news"))` 를 부르면 세 코루틴이 같은 `elapsed` 를 보고 각자 0.5~1.0초 무작위로 잔 뒤 거의 동시에 요청한다. "공개 피드에 예의를 지킨다"는 의도(`cli.py:45-46`)가 무력해진다. 라이브러리 안의 호출부는 모두 순차라(`yonhap.py:108-110`, `queries.py:113-117`) 지금 경로에서는 일어나지 않는다.
- 제안:

```python
# __init__
self._throttle_lock = asyncio.Lock()
# _throttle
async with self._throttle_lock:
    elapsed = time.monotonic() - self._last_request_time
    delay = random.uniform(self.min_delay, self.max_delay)
    if elapsed < delay:
        await asyncio.sleep(delay - elapsed)
    self._last_request_time = time.monotonic()
```

`asyncio.Lock` 은 루프에 묶이므로 `get_client` 처럼 루프가 바뀌면 새로 만들어야 한다(같은 루프 판단을 재사용).

### L-4 (Low) FIPS 모드 파이썬에서 `hashlib.md5()` 가 실패할 수 있다 — PLAUSIBLE

- 위치: `base.py:52`.
- 문제: FIPS 모드로 빌드·설정된 OpenSSL(일부 RHEL 계열)에서는 `hashlib.md5(data)` 가 `ValueError` 를 낸다. 여기 MD5 는 보안 용도가 아니다.
- 실패 시나리오: FIPS 강제 서버에서 첫 기사·공시를 만들 때 `ValueError: [digital envelope routines] unsupported` → 모든 스크레이퍼가 실패한다.
- 제안(해시 값은 그대로라 기존 ID 와 호환된다):

```python
# before
url_hash = hashlib.md5(url.encode()).hexdigest()[:12]
# after
url_hash = hashlib.md5(url.encode(), usedforsecurity=False).hexdigest()[:12]
```

### N-1 (Nit) `**extra` 의 오타가 조용히 버려진다 — CONFIRMED

- 위치: `base.py:188`, `base.py:210`; 모델 `schemas.py:51-70`, `schemas.py:73-87` 에 `model_config` 가 없어 pydantic v2 기본값 `extra="ignore"` 가 적용된다.
- 시나리오: 하위 클래스가 `_make_disclosure(..., rcpt_no=rcept_no)` 처럼 오타를 내면 오류 없이 `rcept_no=""` 가 된다. 그러면 `Deduplicator.default_key` 가 `rcept_no` 대신 `id` 로 떨어진다(`dedup.py:22-24`).
- 제안: 모델에 `model_config = {"extra": "forbid"}` 를 두거나(공개 모델이라 소비자 영향 검토 필요), 최소한 `_make_*` 에서 `set(extra) - set(Model.model_fields)` 를 검사해 `TypeError` 를 낸다.

### N-2 (Nit) 결정적 전송 오류도 재시도한다 / 429 의 `Retry-After` 를 무시한다 — PLAUSIBLE

- 위치: `base.py:146-154`, `base.py:140`.
- `httpx.RequestError` 에는 `UnsupportedProtocol`·`TooManyRedirects`·`DecodingError` 처럼 다시 보내도 같은 결과인 것이 섞여 있다. 기본값에서 6초를 허비하고 같은 예외가 난다.
- 429 대기는 고정 공식(10·20초)이고 서버가 준 `Retry-After` 를 보지 않는다.
- 제안: `except (httpx.TransportError,)` 중에서도 `httpx.TimeoutException`·`httpx.NetworkError` 만 재시도하고, 429 는 `e.response.headers.get("Retry-After")` 가 정수면 그 값(상한 60)을 쓴다.

### N-3 (Nit) 루프가 바뀌면 옛 클라이언트를 닫지 않는다 — PLAUSIBLE

- 위치: `base.py:93-94`, `base.py:106`.
- 죽은 루프에서는 닫을 수 없다는 이유(`base.py:89-90`)는 타당하다. 다만 옛 루프가 **살아 있는** 경우(두 스레드의 루프가 한 인스턴스를 번갈아 쓰는 경우)에도 같이 버려져, 연결 풀이 닫히지 않고 쌓이며 `ResourceWarning` 이 날 수 있다. 라이브러리 안에서는 일어나지 않는다. 문서에 "한 인스턴스는 한 번에 한 루프에서만 쓴다"를 적어 두는 정도면 충분하다.

### N-4 (Nit) `__aenter__` 반환 타입이 없다 — CONFIRMED

- 위치: `base.py:76`.
- 패키지는 `py.typed` 를 싣는다(`CHANGELOG.md:138`). mypy 는 주석 없는 함수의 반환을 `Any` 로 보므로 `async with DartScraper(k) as dart:` 의 `dart` 가 `Any` 가 되어 오타를 못 잡는다.
- 제안:

```python
# before
async def __aenter__(self):
# after
from typing import Self
async def __aenter__(self) -> Self:
```

### N-5 (Nit) `default_headers` 가 가변 클래스 속성이다 — CONFIRMED

- 위치: `base.py:69`.
- 누군가 `self.default_headers["X"] = "y"` 를 쓰면 `BaseScraper` 를 상속하고 자기 dict 를 대입하지 않은 모든 클래스(지금은 `DartScraper`)가 그 헤더를 공유한다. 지금은 그런 코드가 없다.
- 제안: `default_headers: ClassVar[Mapping[str, str]] = MappingProxyType({})`.

### N-6 (Nit) DART 는 공식 API 인데 브라우저 UA 를 보낸다 — CONFIRMED

- 위치: `base.py:45-48` 주석, `base.py:99`; `DartScraper` 에는 `default_headers` 가 없다(`dart.py:131-144`).
- 동작에는 문제가 없다. 주석의 원칙(공식·공개 소스에는 정직한 UA)과 맞추려면 `DartScraper.default_headers = {"User-Agent": LIBRARY_USER_AGENT}` 를 둔다. 바꾸기 전에 실제 DART 로 한 번 확인할 것.

### 점검했고 문제없는 것

- 4xx 를 재시도하지 않는 것(`base.py:56-58`, `base.py:138`) — 토스 차단·DART 404·네이버 401 이 즉시 올라온다. 테스트가 요청 수로 확인한다.
- 예외를 올리기 **전에** 키를 가리는 순서(`base.py:136` → `base.py:139`, `base.py:147` → `base.py:149`).
- 재시도 경고 로그에 URL 이 실리지 않거나(상태 오류), 가린 뒤에 실린다(전송 오류).
- `default_headers` 가 무작위 UA 뒤에 펼쳐져 하위 클래스 UA 가 이긴다(`base.py:99`, `tests/test_news_sources.py::TestYonhap::test_sends_honest_user_agent`).
- 요청별 `headers=` 는 httpx 가 클라이언트 헤더와 합친다 — 네이버 키 헤더가 UA 를 지우지 않는다.
- 루프가 바뀌면 새 클라이언트, 같은 루프에서는 재사용(`base.py:93-101`).
- `close()` 의 멱등성과 재사용 가능성(`base.py:104-109`).
- 첫 요청에 throttle 대기가 없다(`_last_request_time=0`, `base.py:74`).
- 기본 시각이 tz 있는 KST(`base.py:187`, `base.py:209`).
- `make_article_id` 의 결정성(테스트 3개).

## 8. 테스트 커버리지

| 동작 | 테스트 |
|---|---|
| `make_article_id` 결정성·URL 별 차이·형식 | `tests/test_scrapers.py::TestMakeArticleId::test_deterministic`, `::test_different_urls`, `::test_format` |
| `_make_article` 기본 필드 | `tests/test_scrapers.py::TestBaseScraper::test_make_article` |
| `_make_disclosure` 기본 필드 | `tests/test_scrapers.py::TestBaseScraper::test_make_disclosure` |
| 추상 `scrape_news` 구현·기본 `scrape_disclosures` 빈 리스트 | `tests/test_scrapers.py::TestBaseScraper::test_scrape_news_interface`, `::test_scrape_disclosures_default` |
| 4xx(404) 재시도 안 함 + 예외 메시지 키 가림 + `response` 보존 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_http_status_error_message_masks_key` (응답 1개만 등록 — 두 번째 요청이 나가면 pytest-httpx 가 실패시킨다) |
| 관용 경로의 예외 로그에서 키 가림 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_lenient_scrape_exception_log_masks_key` |
| `RequestError` 재시도 후 성공, 경고 로그 `retry 1/2`, 키 가림 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_request_error_retry_log_masks_key` (`max_retries=2`, `asyncio.sleep` 패치) |
| 400 재시도 안 함(토스 차단) | `tests/test_news_sources.py::TestTossBlocked::test_company_news_raises_blocked` (요청 1건 확인), `::test_other_400_unchanged` |
| 5xx 에서 `max_retries=1` 이면 즉시 예외 | `tests/test_doctor.py::test_yonhap_down_fails` |
| `default_headers` 의 UA 덮어쓰기 | `tests/test_news_sources.py::TestYonhap::test_sends_honest_user_agent` |
| 요청별 인증 헤더(네이버) | `tests/test_news_sources.py::TestNaver::test_search_parses_and_sends_keys` |
| `async with` → `close()` | DART·연합·네이버 테스트 대부분이 `async with` 를 쓴다(예: `tests/test_dart_extras.py::TestFetchDocument::test_unzips_and_extracts_text`) |

셸을 쓰지 않는 조건이라 `tests/` 목록을 열거하지 못했다. 위 표는 브리프가 지정한 파일과 추가로 연 `tests/test_news_sources.py`·`tests/test_readme_gallery.py` 기준이다.

테스트가 없는(위 파일들에서 찾지 못한) 분기:

1. **루프 교체**(`base.py:93-94`) — 0.4.0 의 회귀 수정인데, 같은 인스턴스로 `asyncio.run` 을 두 번 부르는 테스트를 찾지 못했다. 예: `s = YonhapScraper(); asyncio.run(s.fetch_feed("market")); asyncio.run(s.fetch_feed("market"))` 가 두 번 다 성공하는지.
2. **다른 루프에서 `close()`**(`base.py:106` 거짓 분기) — 예외 없이 참조만 비우는지.
3. **429 백오프 값**(`base.py:140`) — `asyncio.sleep` 을 목으로 바꿔 10·20초가 넘어가는지, 5xx 는 2·4초인지.
4. **5xx 후 성공** — 503 다음 200 이면 응답을 돌려주는지.
5. **`max_retries=0`**(`base.py:156`) — 지금 동작(`RuntimeError`, 요청 0건)을 고정하거나 L-1 수정 후 1회 시도를 고정.
6. **`_throttle`** — `min_delay=max_delay=0.2` 로 두 번 부를 때 두 번째가 기다리는지(`time.monotonic`·`asyncio.sleep` 목).
7. **`published_at=None` 기본값**(`base.py:187`) — L-2 를 고치든 안 고치든 의도를 테스트로 고정.
