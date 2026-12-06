# src/krx_news_client/redact.py

기준 커밋: ed3ccab

## 2. 역할

로그와 예외 메시지에서 DART API 키를 가린다(`src/krx_news_client/redact.py:1-10`). DART OpenAPI 는 키(`crtfc_key`)를 URL 쿼리로만 받으므로, 요청 URL 이 찍히는 곳마다 키가 남는다.

- httpx 의 `HTTP Request: GET …` INFO 로그
- `raise_for_status` 가 만드는 `HTTPStatusError` 메시지(`for url '…'`)
- 그것을 받아 적는 `logger.exception`

2026-10-18 `scripts/make_hero.py` 실행에서 실제로 터미널에 노출됐다(`redact.py:6`, CHANGELOG 0.5.0 Security). 전역 로그 레벨을 낮춰 숨기지 않는다 — 사용자 로깅 설정은 그대로 두고 레코드와 예외의 문자열에서 `crtfc_key=…` 값만 `***` 로 바꾼다(`redact.py:8-9`).

마스킹 대상은 DART 키뿐이다. 네이버 Client ID·Secret 은 URL 이 아니라 요청 헤더로 가고(`naver.py:151-154`), httpx 는 헤더 값을 로그에 쓰지 않는다. `NaverNewsScraper.__repr__` 가 따로 키를 숨긴다(`naver.py:111-112`).

### 이 모듈을 부르는 곳

| 호출부 | 쓰는 이름 |
|---|---|
| `src/krx_news_client/scrapers/dart.py:25` (import), `:156` | `install_log_masking()` — `DartScraper.__init__` 가 매번 부른다(import 시가 아니라 생성 시) |
| `src/krx_news_client/scrapers/base.py:20` (import), `:136`, `:147` | `scrub_exception(e)` — 모든 스크레이퍼의 `HTTPStatusError`·`RequestError` 를 올리기 전에 |
| `src/krx_news_client/__init__.py:23`, `:62`, `:67` | `SecretMaskingFilter`, `mask_secrets` 를 패키지 최상위로 공개 |
| `tests/test_dart_extras.py:16`, `:18`, `:207-295` | `TestKeyNeverLogged` |

### 이 모듈이 import 하는 것

- 표준: `logging`, `re`, `collections.abc.Iterable`·`Mapping` (`redact.py:14-16`). 라이브러리 내부 의존이 없다(순환 import 위험 없음 — `base.py`·`dart.py` 가 이 모듈을 import 한다).

## 3. 공개 인터페이스

| 이름 | 종류 | 시그니처 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| `_KEY_PATTERN` | 컴파일된 정규식 (`redact.py:18`) | `(crtfc_key=)[^&\s\"'#]+` | — | — | 값은 `&`·공백·따옴표(`"` `'`)·`#` 앞까지. 대소문자 구분 |
| `_MASK` | 치환 문자열 (`redact.py:19`) | `r"\1***"` | — | — | `crtfc_key=***` |
| `MASKED_LOGGERS` | `tuple[str, ...]` 상수 (`redact.py:24-37`) | — | `httpx`, `httpcore`, `httpcore.connection`, `httpcore.http11`, `httpcore.http2`, `httpcore.proxy`, `httpcore.socks`, `krx_news_client.scrapers.base`, `krx_news_client.scrapers.dart` | — | `install_log_masking` 기본 대상 |
| `mask_secrets` | 함수 (`redact.py:40-42`) | `mask_secrets(text: str) -> str` | 가린 문자열 | `TypeError`(문자열이 아님) | 공개 API. 호출자가 직접 URL 을 로그에 쓸 때 쓴다(CHANGELOG 0.5.0) |
| `_mask_arg` | 비공개 함수 (`redact.py:45-53`) | `_mask_arg(value: object) -> object` | 문자열이면 가린 문자열, 아니면 `str()` 에 키가 보일 때만 가린 문자열, 그 밖은 원래 객체 | 삼킨다(`str()` 실패 시 원래 값) | 타입 보존 |
| `scrub_exception` | 함수 (`redact.py:56-69`) | `scrub_exception(exc: BaseException) -> BaseException` | 같은 예외 객체(제자리 변경) | 없음 | `__cause__`/`__context__` 사슬을 따라간다 |
| `SecretMaskingFilter` | `logging.Filter` 하위 클래스 (`redact.py:72-87`) | `SecretMaskingFilter()` | — | — | `filter()` 는 항상 `True`(레코드를 버리지 않는다) |
| `_with_children` | 비공개 함수 (`redact.py:90-104`) | `_with_children(names: Iterable[str]) -> list[str]` | 이름 + 지금 있는 하위 로거 이름 | 없음 | |
| `install_log_masking` | 함수 (`redact.py:107-112`) | `install_log_masking(logger_names: Iterable[str] = MASKED_LOGGERS) -> None` | `None` | 없음 | 로거마다 필터를 한 번만 건다 |

## 4. 데이터 흐름

### 4.1 설치 시점

```mermaid
sequenceDiagram
    participant U as 사용자 코드
    participant D as DartScraper.__init__ (dart.py:146-161)
    participant I as install_log_masking (redact.py:107)
    participant LM as logging.root.manager.loggerDict
    U->>D: DartScraper(key) / from_env()
    D->>I: install_log_masking() (dart.py:156)
    I->>LM: 지금 있는 로거 이름 목록 (redact.py:99)
    I->>I: MASKED_LOGGERS + 그 하위 로거 (redact.py:100-104)
    loop 각 이름
        I->>I: logging.getLogger(name) (없으면 만든다) (redact.py:110)
        alt SecretMaskingFilter 없음
            I->>I: addFilter(SecretMaskingFilter()) (redact.py:111-112)
        end
    end
```

- 라이브러리를 import 만 해서는 아무 로거도 건드리지 않는다(`dart.py:155` 주석). `DartScraper` 를 처음 만들 때 설치된다.
- 로거 필터는 **그 로거에서 만들어진 레코드**에만 걸리고 하위 로거에서 전파된 레코드는 지나친다(`redact.py:93-94`). httpcore 는 `httpcore.http11`·`httpcore.connection` 같은 하위 로거로만 찍으므로, 이름을 미리 적어 두고(`redact.py:27-34`) 설치 시점에 존재하는 하위 로거를 찾아 함께 건다(`redact.py:99-104`). 아직 import 되지 않은 모듈(http2·socks)의 로거는 `getLogger` 가 미리 만들어 두므로, 나중에 그 모듈이 같은 이름으로 `getLogger` 하면 필터가 걸린 같은 객체를 받는다(`redact.py:27-29`).
- `DartScraper` 를 만들 때마다 다시 돌므로, 그 사이에 새로 생긴 하위 로거도 다음 생성 때 걸린다.

### 4.2 레코드·예외가 지나가는 길

```mermaid
flowchart LR
    R["httpx: logger.info('HTTP Request: %s %s …', method, URL, …)"] --> F["SecretMaskingFilter.filter (75-87)"]
    F --> M1["msg 가 str → mask_secrets (76-77)"]
    F --> M2["args tuple/Mapping → _mask_arg 각각 (78-82)<br/>httpx.URL 객체는 str() 에 키가 보이면 가린 str 로 바뀜"]
    F --> M3["exc_info[1] → scrub_exception (83-84)"]
    F --> M4["exc_text → mask_secrets (85-86)"]
    F --> H[핸들러·포매터]
    E["base._request 의 HTTPStatusError / RequestError"] --> S["scrub_exception(e) (base.py:136, 147)"]
    S --> A["args 안의 str 에 키가 있으면 args 를 가린 값으로 교체 (66-67)"]
    A --> N["__cause__ 또는 __context__ 로 다음 (68)"]
    S --> Up["예외를 그대로 raise — 타입·request·response 속성 유지"]
```

- 예외 메시지 마스킹은 `args` 를 바꾸는 방식이다. `httpx.HTTPStatusError`·`RequestError` 의 `str()` 은 `args[0]` 이므로 `str(e)`·`repr(e)` 모두에서 키가 사라진다(`tests/test_dart_extras.py:225-234`). `e.request.url`·`e.response` 속성은 그대로라 호출부의 `except`·상태 코드 검사는 바뀌지 않는다(`redact.py:59-60`).
- `DartScraper.scrape_disclosures` 의 `logger.exception(...)` (`dart.py:418-420`)은 `krx_news_client.scrapers.dart` 로거에서 나오므로 필터가 걸린다. 이미 `base._request` 에서 예외가 가려져 있고, 필터가 `exc_info` 를 한 번 더 훑는다.

## 5. 함수·클래스별 상세

### `_KEY_PATTERN`, `_MASK` — `redact.py:18-19`

- 그룹 1 이 `crtfc_key=` 접두, 값은 `[^&\s"'#]+` (한 글자 이상). 값이 비어 있으면(`crtfc_key=&`) 매치하지 않는다 — 가릴 것이 없다.
- 끝 구분자에 `)`·`>`·`,`·`;` 는 없다. `"…crtfc_key=abc)"` 는 `)` 까지 가려진다(과잉 마스킹, 해는 없다).
- 대소문자를 구분한다(`CRTFC_KEY=` 는 안 가린다). 퍼센트 인코딩된 `crtfc_key%3D…` 도 안 가린다(7절 Nit).

### `MASKED_LOGGERS` — `redact.py:24-37`

- `httpx`(요청 URL INFO 로그), `httpcore` + 하위 다섯 개(DEBUG 트레이스; 지금은 URL 이 없지만 형식이 바뀔 수 있다, `redact.py:21-23`), 라이브러리의 `scrapers.base`(재시도 경고 `base.py:141-153`), `scrapers.dart`(관용 경로 예외 로그).
- `krx_news_client.scrapers.toss`·`naver`·`yonhap`·`queries`·`companies` 는 없다 — DART 키가 그 로거로 흐르지 않는다.

### `mask_secrets(text)` — `redact.py:40-42`

- `_KEY_PATTERN.sub(_MASK, text)`. 키가 여러 번 나오면 모두 가린다. 이미 가린 문자열에 다시 적용해도 `crtfc_key=***` 그대로다(멱등).
- `text` 가 `str` 이 아니면 `re` 가 `TypeError` 를 낸다.

### `_mask_arg(value)` — `redact.py:45-53`

- `str` 이면 무조건 `mask_secrets` (`:47-48`).
- 아니면 `str(value)` 를 시도하고, 실패하면(어떤 예외든) 원래 값을 돌려준다(`:49-52`, "로그 필터가 로깅을 깨뜨리면 안 된다").
- `str()` 결과에 키가 보일 때만 가린 **문자열**로 바꾸고, 아니면 원래 객체를 돌려준다(`:53`). 그래서 `%d` 에 들어갈 정수 인자 등은 타입이 유지되어 포매팅이 깨지지 않는다.
- 부작용: 값의 `__str__` 을 한 번 부른다(무거운 객체면 비용).

### `scrub_exception(exc)` — `redact.py:56-69`

- `seen` 에 `id()` 를 넣어 순환 사슬을 끊는다(`:62-65`).
- 각 예외에서 `args` 중 **문자열인** 것에 키가 있을 때만(`:66`) 모든 `args` 를 `_mask_arg` 로 바꾼다(`:67`). 비문자열 인자(예: `httpx.URL` 객체 하나)만 있는 예외는 건너뛴다(7절 Nit).
- 다음은 `__cause__` 가 있으면 그것, 없으면 `__context__` (`:68`). 둘 다 있고 서로 다르면 `__context__` 쪽은 따라가지 않는다 — 트레이스백도 `raise … from …` 이면 `__suppress_context__` 로 context 를 숨기므로 출력과 일치한다.
- `ExceptionGroup` 의 하위 예외, `__notes__`(PEP 678), 예외의 다른 속성은 건드리지 않는다.
- 부작용: 넘겨받은 예외 객체(와 사슬)를 **제자리에서** 바꾼다. 반환값은 같은 객체다.

### `class SecretMaskingFilter(logging.Filter)` — `redact.py:72-87`

#### `filter(record)` — `:75-87`

- `record.msg` 가 `str` 이면 `mask_secrets` (`:76-77`). 비문자열 `msg`(예: 예외 객체나 URL 객체를 직접 `logger.error(obj)`)는 건드리지 않는다(7절 L-1).
- `record.args` (`:78-82`): `Mapping` 이면 값마다, `tuple` 이면 원소마다 `_mask_arg`. `None`·빈 튜플은 그대로.
- `record.exc_info` 가 튜플이고 예외 객체가 있으면 `scrub_exception` (`:83-84`) — 포매터가 트레이스백을 만들 때 가린 메시지를 쓴다.
- `record.exc_text`(포매터가 캐시한 트레이스백 문자열)가 있으면 가린다(`:85-86`). 보통 필터는 핸들러보다 먼저 돌아 이 시점엔 `None` 이다.
- 항상 `True` — 레코드를 버리지 않는다(`:87`, `tests/test_dart_extras.py:221-223` 가 로그가 남는 것을 확인).
- `record.stack_info`, `extra=` 로 붙인 사용자 필드는 가리지 않는다.
- 부작용: 레코드와 그 예외 객체를 제자리에서 바꾼다.

### `_with_children(names)` — `redact.py:90-104`

- `logging.root.manager.loggerDict` 의 키를 리스트로 복사(`:99`)한 뒤 이름마다 자기 자신 + `name + "."` 으로 시작하는 이름을 모은다(`:100-104`). `PlaceHolder` 항목(자식만 있고 아직 `getLogger` 되지 않은 부모)도 이름으로 포함되며, 이후 `getLogger` 가 실제 로거로 만든다.
- 결과에 중복이 있을 수 있다(예: `httpcore` 의 하위로 `httpcore.http11` 이 한 번, 목록 자체에서 한 번). 설치 쪽 중복 검사로 무해하다.

### `install_log_masking(logger_names)` — `redact.py:107-112`

- 이름마다 `getLogger`, 이미 `SecretMaskingFilter` 인스턴스가 있으면 건너뛰고 없으면 새로 붙인다(`:110-112`; `tests/test_dart_extras.py:257-262`).
- 스레드: 검사와 추가 사이에 잠금이 없어, 두 스레드가 동시에 `DartScraper` 를 만들면(`easy` 의 작업 스레드 등) 같은 로거에 필터가 두 개 붙을 수 있다. 마스킹이 멱등이라 결과는 같고 비용만 두 배다.

## 6. 오류·예외 모델

이 모듈은 로깅을 깨뜨리지 않도록 설계됐다.

| 경로 | 언제 | 결과 |
|---|---|---|
| `_mask_arg` 의 `str()` 실패 (`:49-52`) | 인자의 `__str__` 이 예외 | 삼키고 원래 값 반환 — 포매터가 나중에 같은 예외를 만나면 logging 의 기본 처리(`handleError`)로 간다 |
| `mask_secrets` 에 비문자열 | 공개 API 오용 | `TypeError` 가 호출자에게 |
| `scrub_exception` | 예외 없음 | 제자리 변경 |
| `SecretMaskingFilter.filter` | 예외 없음(내부 호출이 모두 안전) | 항상 `True` |

## 7. 리뷰 소견

### L-1 (Low) — 비문자열 `record.msg` 와 비문자열 예외 인자는 가리지 않는다

- 위치: `src/krx_news_client/redact.py:76`, `src/krx_news_client/redact.py:66`
- 문제: 필터는 `msg` 가 `str` 일 때만 가리고, `scrub_exception` 은 `args` 중 `str` 에 키가 있을 때만 바꾼다. `_mask_arg` 는 비문자열도 `str()` 으로 검사할 수 있는데 이 두 곳에서는 쓰지 않는다.
- 실패 시나리오: 라이브러리 코드는 지금 문자열 `msg` 만 쓰고, 올리는 httpx 예외의 `args[0]` 도 문자열이라 현재 노출 경로는 확인되지 않았다. 다만 마스킹 대상 로거(`httpx`·`httpcore.*`)에서 앞으로 `logger.debug(request)`(객체 `msg`)처럼 찍히거나, httpx 가 `args` 에 `URL` 객체를 넣는 예외를 만들면 키가 그대로 나간다 — 이 모듈은 "형식이 바뀔 수 있다"(`:21-23`)를 전제로 설계됐는데 이 두 지점만 그 전제를 따르지 않는다.
- 제안:

```python
# before (redact.py:76-77)
if isinstance(record.msg, str):
    record.msg = mask_secrets(record.msg)
# after
record.msg = _mask_arg(record.msg)

# before (redact.py:66-67)
if any(isinstance(a, str) and _KEY_PATTERN.search(a) for a in current.args):
    current.args = tuple(_mask_arg(a) for a in current.args)
# after
masked = tuple(_mask_arg(a) for a in current.args)
if masked != current.args:
    current.args = masked
```

- 확신도: CONFIRMED (코드 경로), 실제 노출은 PLAUSIBLE(지금 httpx 버전에서는 일어나지 않는다).

### Nit

- `src/krx_news_client/redact.py:18` — 대소문자(`CRTFC_KEY=`)와 퍼센트 인코딩(`crtfc_key%3D…`, URL 이 다른 URL 의 쿼리로 들어갈 때)을 놓친다. `re.compile(r"(crtfc_key(?:=|%3D))[^&\s\"'#]+", re.I)` 로 넓힐 수 있다. 지금 라이브러리 경로에서는 둘 다 생기지 않는다. CONFIRMED (패턴), 영향 PLAUSIBLE.
- `src/krx_news_client/redact.py:107-112` — 동시 설치 경합으로 같은 로거에 필터가 둘 붙을 수 있다. 멱등이라 무해하다. `threading.Lock` 으로 감싸면 깔끔하다. CONFIRMED.
- 잔여 위험(이 모듈 범위 밖): `HTTPStatusError.request.url` 속성에는 키가 그대로 있다. 소비자가 `logger.error("%s", e.request.url)` 를 **자기 로거**에 찍거나, 지역 변수까지 수집하는 오류 수집기(Sentry `with_locals`)를 쓰면 `search_disclosures` 프레임의 `params` dict(`dart.py:215-221`)에 든 키가 나간다. CHANGELOG 0.5.0 이 "직접 URL 을 로그에 쓰는 호출부는 `mask_secrets()`"라고 안내한다.

### 확인했고 문제없는 것(마스킹 범위)

- httpx 요청 INFO 로그의 URL 인자(`httpx.URL` 객체) — `_mask_arg` 가 `str()` 로 검사해 가린다(`tests/test_dart_extras.py::TestKeyNeverLogged::test_httpx_request_log_masks_key`).
- `HTTPStatusError` 의 `str`·`repr` (`::test_http_status_error_message_masks_key`).
- 관용 경로 `logger.exception` 의 트레이스백(`::test_lenient_scrape_exception_log_masks_key`).
- `RequestError` 재시도 경고(`base.py:150-153`)의 `%s` 예외 인자(`::test_request_error_retry_log_masks_key`).
- httpcore 하위 로거(`::test_httpcore_child_logger_masks_key`, `::test_every_existing_httpcore_logger_is_masked`).
- 중복 설치 방지(`::test_filter_installed_once`).
- 사용자 로그 레벨·핸들러를 바꾸지 않는다 — 필터만 더한다.
- `DartAPIError`·`DartQuotaExceededError` 메시지는 DART 상태·메시지만 담고 URL 이 없다(`dart.py:237-241`, `:329-336`).
- `doctor` 는 키 값 대신 개수만 찍는다(`doctor.py:105`).
- 네이버 키는 헤더라 이 모듈의 대상이 아니며, httpx·httpcore 로그는 헤더 값을 찍지 않는다.

## 8. 테스트 커버리지

| 동작 | 테스트 |
|---|---|
| httpx 요청 로그에서 키 가림, 로그는 남음 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_httpx_request_log_masks_key` |
| `HTTPStatusError` 메시지·repr, `response` 속성 유지 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_http_status_error_message_masks_key` |
| 관용 경로 예외 로그(트레이스백 포함) | `tests/test_dart_extras.py::TestKeyNeverLogged::test_lenient_scrape_exception_log_masks_key` |
| `RequestError` 재시도 경고 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_request_error_retry_log_masks_key` |
| 필터 한 번만 설치 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_filter_installed_once` |
| httpcore 하위 로거 네 개 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_httpcore_child_logger_masks_key` |
| 존재하는 모든 httpcore 하위 로거 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_every_existing_httpcore_logger_is_masked` |
| `mask_secrets` 쿼리 중간·따옴표 끝·키 없음 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_mask_secrets` |

테스트가 없는 분기:

1. `Mapping` 형 `record.args` (`:79-80`).
2. `exc_text` 가 이미 있는 레코드(`:85-86`).
3. `_mask_arg` 에서 `str()` 이 예외를 내는 인자(`:49-52`).
4. `scrub_exception` 의 순환 사슬(`seen`, `:62-65`)과 `__cause__` 가 있는 사슬.
5. 비문자열 `msg`·비문자열 예외 인자(L-1).
6. `httpcore.socks` 는 매개변수 목록에 없다(`test_httpcore_child_logger_masks_key` 의 parametrize 는 connection·http11·http2·proxy).
