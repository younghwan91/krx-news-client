# src/krx_news_client/scrapers/dart.py

기준 커밋: ed3ccab

> 이 문서의 `path:line` 은 모두 위 커밋 기준이다. 파일은 461줄이다. 상속받는 HTTP·재시도·throttle·모델 조립 규칙은 `docs/code_reviews/src/krx_news_client/scrapers/base.py.md` 에 있다.

## 2. 역할

금융감독원 OpenDART(공식 Open API)를 부르는 `DartScraper` 와 그 보조 함수·예외를 둔 모듈이다. 이 레포의 네 소스 가운데 MCP 에 노출되는 유일한 소스이고(`mcp_server.py:7-10`), 토스 차단 뒤에도 영향이 없는 소스다(`toss.py:79`).

하는 일:

1. **공시 검색**(`list.json`) — 원본 JSON 한 페이지(`search_disclosures`, `dart.py:192-242`), 한 구간 전 페이지(`search_disclosures_all`, `dart.py:244-267`), 3개월 넘는 구간(`search_disclosures_range`, `dart.py:269-296`), 그리고 `Disclosure` 모델로 바꾼 관용 경로(`scrape_disclosures`, `dart.py:367-461`).
2. **회사 목록**(`corpCode.xml`) — 상장사만 `Company` 로(`fetch_companies`, `dart.py:298-308`; `parse_corp_code_xml`, `dart.py:98-118`).
3. **공시 원문**(`document.xml`) — zip 안의 파일마다 `DisclosureDocument`(`fetch_document`, `dart.py:338-347`; `_unzip_document`, `dart.py:349-365`).
4. **여러 키 로테이션** — 일한도 소진(status `020`)이면 다음 키(`_next_key`, `dart.py:184-187`).
5. **키 가리기 설치** — 생성자에서 `install_log_masking()`(`dart.py:156`).
6. **구간 분할** — `quarter_ranges`(`dart.py:73-86`)가 `corp_code` 없는 검색의 달력 3개월 제한에 맞춰 나눈다.

설계 제약(`CLAUDE.md:25`): `search_disclosures*` 는 **엄격**(오류를 올림, 백필용), `scrape_disclosures` 는 **관용**(로그 후 계속, 폴링용)이다. 이 구분은 되돌리지 않는다.

### 이 모듈을 import 하는 곳

| 위치 | 가져가는 것 | 쓰임 |
|---|---|---|
| `src/krx_news_client/__init__.py:25-30` | `DartAPIError`, `DartQuotaExceededError`, `DartScraper`, `quarter_ranges` | 공개 API 재노출 |
| `src/krx_news_client/companies.py:22` | `DartScraper`, `parse_corp_code_xml` | `CompanyDirectory.from_corp_code_xml`(`companies.py:72-75`), `load_companies` 가 `dart.fetch_companies()` 를 하루 캐시(`companies.py:114-121`) |
| `src/krx_news_client/queries.py:14` | `DartScraper` | `recent_disclosures` 가 회사별(`corp_code`) 또는 전체 시장으로 `scrape_disclosures` 를 부른다(`queries.py:114-116`, `queries.py:121`). `disclosure_text` 가 `fetch_document`(`queries.py:143`) |
| `src/krx_news_client/easy.py:22` | `DartScraper` | `_dart(api_key)` = `DartScraper(api_key)` 또는 `DartScraper.from_env()`(`easy.py:38-39`). `get_disclosures`·`read_disclosure`·`find_company` 가 `async with` 로 쓴다(`easy.py:119`, `easy.py:140`, `easy.py:154`) |
| `src/krx_news_client/cli.py:41` | `DartAPIError`, `DartQuotaExceededError`, `DartScraper` | `_dart_from_env`(`cli.py:137-141`), `_codes`(`cli.py:148`), `watch`(`cli.py:255-256`), 예외 → 종료 코드 1(`cli.py:406-409`) |
| `src/krx_news_client/doctor.py:22` | 위 세 가지 | `from_env(env=env)`(`doctor.py:83`), 오늘 날짜 `search_disclosures(page_count=1)` 한 번(`doctor.py:90-93`), 예외별 메시지(`doctor.py:94-104`) |
| `src/krx_news_client/mcp_server.py:30` | 위 세 가지 | 기본 팩토리 `DartScraper.from_env`(`mcp_server.py:49`), `ValueError` → 키 안내 `ToolError`(`mcp_server.py:71-75`), DART 예외 → `ToolError(str(e))`(`mcp_server.py:85-88`) |
| `src/krx_news_client/redact.py:36` | (로거 이름) | `"krx_news_client.scrapers.dart"` 로거에 마스킹 필터 |
| tests | — | §8 |

### 이 모듈이 import 하는 것

- 표준 라이브러리: `calendar`(`dart.py:3`, `monthrange`), `io`(`dart.py:4`, `BytesIO`), `logging`(`dart.py:5`), `os`(`dart.py:6`, `environ`), `re`(`dart.py:7`), `zipfile`(`dart.py:8`), `Mapping`/`Sequence`(`dart.py:9`), `date`/`datetime`/`timedelta`(`dart.py:10`), `Any`(`dart.py:11`).
- 서드파티: `bs4.BeautifulSoup`(`dart.py:13`), `lxml.etree`(`dart.py:14`).
- 패키지 안: `schemas` 의 `KST`, `Company`, `Disclosure`, `DisclosureDocument`, `NewsArticle`, `NewsSource`, `is_correction`(`dart.py:16-24`); `redact.install_log_masking`(`dart.py:25`); `base.BaseScraper`(`dart.py:26`).

## 3. 공개 인터페이스

### 3.1 모듈 수준

| 이름 | 종류 | 시그니처/값 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| `logger` | 모듈 변수 | `logging.getLogger(__name__)` (`dart.py:28`) | — | — | 마스킹 필터 대상(`redact.py:36`) |
| `DETAIL_URL` | 상수 | `"https://dart.fss.or.kr/dsaf001/main.do?rcept_no={rcept_no}"` (`dart.py:30`) | — | — | `Disclosure.url`·`id` 의 원천. 바꾸면 모든 공시 ID 가 바뀐다 |
| `DEFAULT_KEY_ENV` | 상수 | `("DART_API_KEY", "DART_API_KEY_2", "DART_API_KEY_3")` (`dart.py:33`) | — | — | scalp-it 과 같은 이름 |
| `MAX_SPAN_MONTHS` | 상수 | `3` (`dart.py:38`) | — | — | `quarter_ranges` 분할 폭 |
| `QUOTA_EXHAUSTED_STATUS` | 상수 | `"020"` (`dart.py:41`) | — | — | |
| `_OK` / `_NO_DATA` | 비공개 상수 | `"000"` / `"013"` (`dart.py:42-43`) | — | — | |
| `DartQuotaExceededError` | 예외 | `class DartQuotaExceededError(Exception)` (`dart.py:46-53`) | — | — | 모든 키가 020. 키가 없을 때도 쓰인다(§7 L-2) |
| `DartAPIError` | 예외 | `class DartAPIError(Exception)` (`dart.py:56-63`) | — | — | 000·013·020 외 상태 |
| `_add_months` | 비공개 함수 | `(day: date, months: int) -> date` (`dart.py:66-70`) | 달력 월 덧셈, 말일 넘침은 그 달 말일 | `ValueError`(연도 범위 밖) | |
| `quarter_ranges` | 함수 | `(start: str, end: str) -> list[tuple[str, str]]` (`dart.py:73-86`) | `YYYYMMDD` 쌍 목록, 각 구간 ≤ 달력 3개월 | `ValueError`(형식 불일치) | `start > end` 면 `[]`(테스트로 고정됨) |
| `_html_to_text` | 비공개 함수 | `(markup: str) -> str` (`dart.py:89-95`) | 태그·style·script·head 를 걷어낸 줄 단위 텍스트 | — | |
| `parse_corp_code_xml` | 함수 | `(content: bytes) -> list[Company]` (`dart.py:98-118`) | 종목코드 있는 회사만 | `zipfile.BadZipFile`, `IndexError`(빈 zip), `lxml.etree.XMLSyntaxError`, `pydantic.ValidationError` | zip 또는 풀린 XML 모두 받는다. 패키지 최상위로는 노출되지 않는다 |
| `_decode` | 비공개 함수 | `(raw: bytes) -> str` (`dart.py:121-128`) | UTF-8 → cp949 → UTF-8(replace) | — | |

### 3.2 `DartScraper(BaseScraper)` — `dart.py:131-461`

| 이름 | 종류 | 시그니처 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| `source` | 클래스 속성 | `NewsSource.DART` (`dart.py:132`) | — | — | ID 접두 `dart:` |
| `base_url` | 클래스 속성 | `"https://opendart.fss.or.kr/api"` (`dart.py:133`) | — | — | 세 엔드포인트의 접두 |
| `min_delay` / `max_delay` | 조정용 클래스 속성 | `0.0` / `0.0` (`dart.py:143-144`) | — | — | throttle 없음. 이유는 `dart.py:135-142` 주석(공식 API, 제약은 일한도뿐, 백필이 몇 시간 걸리게 하지 않음) |
| `timeout` | 조정용(상속) | `15.0` (`base.py:66`) | — | — | `corpCode.xml`(약 3.6MB)도 이 값. httpx 에서는 읽기 간격 한도라 큰 파일도 대개 괜찮다 |
| `max_retries` | 조정용(상속) | `3` (`base.py:67`) | — | — | 총 시도 수. HTTP 429·5xx·전송 오류에만 적용. DART 의 `020` 은 HTTP 200 이라 여기 해당하지 않는다 |
| `api_keys` | 인스턴스 속성 | `list[str]` (`dart.py:158`) | — | — | 빈 문자열 제거 |
| `api_key` | 인스턴스 속성 | `str` (`dart.py:160`) | — | — | 하위호환 별칭 = 첫 키 또는 `""` |
| `_key_cursor` | 인스턴스 속성 | `int` (`dart.py:161`) | — | — | 로테이션 위치. 인스턴스 안에서 모든 메서드가 공유 |
| `__init__` | 생성자 | `(self, api_key: str \| Sequence[str]) -> None` (`dart.py:146-161`) | — | `TypeError`(`None` 등 반복 불가) | 마스킹 필터 설치 |
| `from_env` | 클래스 메서드 | `(cls, names: Sequence[str] = DEFAULT_KEY_ENV, env: Mapping[str, str] \| None = None) -> DartScraper` (`dart.py:163-182`) | 키를 모은 인스턴스 | `ValueError`(키 하나도 없음, 발급처 URL 포함) | |
| `_next_key` | 비공개 메서드 | `(self) -> str` (`dart.py:184-187`) | 다음 키 | `ZeroDivisionError`(키 없음 — 호출부가 먼저 막는다) | |
| `scrape_news` | 비동기 메서드 | `(self) -> list[NewsArticle]` (`dart.py:189-190`) | `[]` | — | 추상 메서드 충족용 |
| `search_disclosures` | 비동기 메서드 | `(self, *, bgn_de: str, end_de: str, corp_cls: str \| None = None, page_no: int = 1, page_count: int = 100, corp_code: str \| None = None) -> dict[str, Any]` (`dart.py:192-242`) | DART JSON 원본(013 이면 빈 목록으로 정규화) | `DartQuotaExceededError`, `DartAPIError`, `httpx.HTTPStatusError`, `httpx.RequestError`, `json.JSONDecodeError`(`ValueError`) | **엄격** |
| `search_disclosures_all` | 비동기 메서드 | `(self, *, bgn_de: str, end_de: str, corp_cls: str \| None = None) -> list[dict[str, Any]]` (`dart.py:244-267`) | 모든 페이지의 `list` 행 | 위와 같음 | **엄격**. `corp_code` 인자 없음 |
| `search_disclosures_range` | 비동기 메서드 | `(self, *, bgn_de: str, end_de: str, corp_cls: str \| Sequence[str] \| None = None) -> list[dict[str, Any]]` (`dart.py:269-296`) | 구간×시장 전부의 행 | 위 + `ValueError`(날짜 형식) | **엄격** |
| `fetch_companies` | 비동기 메서드 | `(self) -> list[Company]` (`dart.py:298-308`) | 상장사 목록 | `DartQuotaExceededError`, `DartAPIError`(013 포함), httpx 예외, zip/XML 파싱 예외 | **엄격** |
| `_fetch_zip` | 비공개 비동기 메서드 | `(self, url: str, params: dict[str, str], what: str) -> bytes \| None` (`dart.py:310-336`) | zip 바이트 또는 `None`(013) | `DartQuotaExceededError`, `DartAPIError`, httpx 예외 | |
| `fetch_document` | 비동기 메서드 | `(self, rcept_no: str) -> list[DisclosureDocument]` (`dart.py:338-347`) | 파일별 원문, 013 이면 `[]` | `_fetch_zip` 과 같음 + `zipfile.BadZipFile` | **엄격**(013 만 빈 리스트) |
| `_unzip_document` | 정적 메서드 | `(rcept_no: str, content: bytes) -> list[DisclosureDocument]` (`dart.py:349-365`) | | `zipfile.BadZipFile` | |
| `scrape_disclosures` | 비동기 메서드 | `(self, *, bgn_de: str \| None = None, end_de: str \| None = None, corp_cls: str \| None = None, corp_code: str \| None = None) -> list[Disclosure]` (`dart.py:367-461`) | `Disclosure` 목록 | `DartQuotaExceededError` 만 올린다(+ 행 매핑 중의 `ValidationError`, §7 L-4) | **관용**. 키 없으면 경고 후 `[]` |

## 4. 데이터 흐름

### 4.1 HTTP 엔드포인트

모든 요청은 `BaseScraper.fetch`(GET)를 탄다(`dart.py:228`, `dart.py:321`). 공통 조건:

- 인증: 쿼리 파라미터 `crtfc_key`(헤더 인증이 없다). 그래서 URL 이 찍히는 로그·예외마다 가려야 한다(`redact.py:1-10`).
- 타임아웃 15초(`base.py:66`), `follow_redirects=True`(`base.py:98`), 브라우저 UA 무작위 1종(`base.py:99`; `DartScraper` 에 `default_headers` 없음).
- throttle 없음(`dart.py:143-144`). 호출 간격을 두려면 호출부가 직접 잔다(`dart.py:140-142`).
- HTTP 수준 재시도: 429 → 10·20초, 5xx·전송 오류 → 2·4초, 3번째 실패에서 예외(`base.py:128-154`). DART 의 업무 오류(010·013·020 …)는 HTTP 200 본문으로 오므로 이 재시도와 무관하다.

| 메서드 | URL | 파라미터 | 성공 응답 | 실패 응답 |
|---|---|---|---|---|
| `search_disclosures` | `GET {base_url}/list.json` (`dart.py:228`) | `crtfc_key`, `bgn_de`, `end_de`, `page_no`(문자열), `page_count`(문자열), 선택 `corp_cls`, 선택 `corp_code` (`dart.py:215-226`) | JSON `{"status":"000", "message", "page_no", "page_count", "total_count", "total_page", "list":[…]}` | JSON `{"status":"0xx", "message":"…"}` |
| `fetch_companies` | `GET {base_url}/corpCode.xml` (`dart.py:305`) | `crtfc_key` 만 | zip(`PK` 로 시작), 안에 `CORPCODE.xml` 하나 | XML `<result><status>…</status><message>…</message></result>` |
| `fetch_document` | `GET {base_url}/document.xml` (`dart.py:345`) | `crtfc_key`, `rcept_no` | zip, 파일 1개 이상 | 위와 같은 XML |

보내지 않는 `list.json` 파라미터(`pblntf_ty`, `pblntf_detail_ty`, `last_reprt_at`, `sort`, `sort_mth`)는 DART 기본값을 따른다. DART 개발가이드상 기본 정렬은 접수일자 내림차순이다 — 이 레포에서 실측 기록은 찾지 못했다(PLAUSIBLE).

### 4.2 키 로테이션 — `search_disclosures`·`_fetch_zip` 공통

```mermaid
flowchart TD
    A[호출] --> B{api_keys 비었나?}
    B -- 예 --> Q1[DartQuotaExceededError<br/>'no DART API key configured']
    B -- 아니오 --> L[len api_keys 번 반복]
    L --> K[_next_key: keys cursor % n, cursor += 1]
    K --> R[fetch]
    R --> S{status}
    S -- 000 / zip --> OK[반환]
    S -- 013 --> ND[빈 결과 반환<br/>list.json: 빈 목록 dict / zip: None]
    S -- 020 --> L
    S -- 그 밖 --> E[DartAPIError]
    L -- 반복 끝 --> Q2[DartQuotaExceededError<br/>'all N configured DART key(s) exhausted…']
```

- 커서는 **시도마다** 1 늘고 호출이 끝나도 되돌리지 않는다(`dart.py:186`). 그래서 연속 호출은 키를 돌아가며 쓰고(부하 분산), 한 호출 안에서는 `n` 번 연속 증가로 모든 키를 한 번씩 거친다 — 단 다른 코루틴이 그 사이에 커서를 움직이지 않을 때만이다(§7 M-2).
- 소진된 키를 기억하지 않는다. 키 3개 중 1개가 소진되면 그 키 차례가 올 때마다 020 응답 한 번을 더 받고 넘어간다.

### 4.3 `search_disclosures` 단계

1. 키 없음 → `DartQuotaExceededError`(`dart.py:210-211`).
2. 키마다(`dart.py:214`): 파라미터 조립(`dart.py:215-226`). `corp_cls`·`corp_code` 는 참일 때만 싣는다(빈 문자열이면 생략 = 전체).
3. `resp.json()`(`dart.py:229`) — HTTP 200 인데 JSON 이 아니면 `json.JSONDecodeError`. 최상위가 dict 가 아니면 다음 줄 `data.get` 에서 `AttributeError`.
4. `status == "000"`: `data.setdefault("list", [])` 후 원본 dict 반환(`dart.py:231-233`). `list` 가 `null` 로 오면 `None` 이 그대로 남는다 — 호출부는 `payload.get("list") or []` 로 읽는다(`dart.py:263`, `dart.py:422`).
5. `status == "013"`: `{**data, "list": [], "total_page": 0, "total_count": 0}`(`dart.py:234-236`). `status`·`message` 는 `"013"`·원문 그대로 남는다.
6. 그 밖: `last_message = "<status> <message>"`(`dart.py:237`). `020` 이 아니면 `DartAPIError("DART API error: …")`(`dart.py:238-239`).
7. 모든 키가 020 → `DartQuotaExceededError`(`dart.py:240-242`).

`corp_code` 를 주면 DART 의 3개월 제한이 없다(`dart.py:225`, 2026-12-06 확인: 10년도 000).

### 4.4 `search_disclosures_all` / `search_disclosures_range`

- `search_disclosures_all`(`dart.py:257-267`): `page=1` 부터 `search_disclosures(page_no=page)` → `rows.extend(list or [])` → `total_page = int(total_page or 0)` → `page >= total_page` 면 반환. 013(`total_page=0`)은 첫 페이지에서 끝난다. `page_count` 는 기본 100. 페이지 사이에 중복 제거는 없다(§7 L-5).
- `search_disclosures_range`(`dart.py:285-296`): `corp_cls` 가 `None`·문자열이면 `[corp_cls]`, 그 밖의 시퀀스면 `list(corp_cls)`. `quarter_ranges(bgn_de, end_de)` 의 각 구간 × 각 시장마다 `search_disclosures_all` 을 불러 이어 붙인다. 순서는 구간 우선, 그 안에서 시장 순(`tests/test_dart_extras.py::TestSearchDisclosuresRange::test_loops_spans_and_classes`). 중간에 한도가 차면 `DartQuotaExceededError` 로 멈추고 그때까지 모은 행은 버려진다(반환되지 않는다). 이어받기는 호출부 몫이다(`dart.py:281-283`).

### 4.5 `scrape_disclosures` — 관용 경로와 필드 매핑

```mermaid
sequenceDiagram
    participant Caller as 호출부 (queries / 폴러)
    participant S as scrape_disclosures
    participant SD as search_disclosures
    Caller->>S: bgn_de?, end_de?, corp_cls?, corp_code?
    alt api_keys 비어 있음
        S-->>Caller: warning 로그, []
    end
    S->>S: 기본 범위 = 어제~오늘 (KST)
    loop page = 1..
        S->>SD: (bgn_de, end_de, corp_cls, page, corp_code)
        alt DartQuotaExceededError
            SD-->>Caller: 그대로 전파 (모은 행 버림)
        else 그 밖의 모든 Exception
            S->>S: logger.exception, 루프 중단 (부분 결과)
        else 정상
            SD-->>S: payload
            S->>S: rows += list, page >= total_page 면 중단
        end
    end
    S->>S: 행마다 _make_disclosure
    S-->>Caller: list[Disclosure], info 로그
```

1. 키 없음 → `logger.warning(...)`, `[]`(`dart.py:396-398`). 엄격 경로와 달리 예외가 아니다.
2. 기본 날짜(`dart.py:402-405`): `today = now(KST)`, `yesterday = today - 1일`. `bgn_de` 가 비면 어제, `end_de` 가 비면 오늘(`YYYYMMDD`). KST 로 재는 이유는 UTC 로 재면 KST 09:00 전에 하루 전 날짜가 나오기 때문이다(`dart.py:400-401`).
3. 페이지 루프(`dart.py:407-426`): `search_disclosures(..., page_no=page, corp_code=corp_code)`. `page_count` 는 기본 100.
   - `DartQuotaExceededError` 는 다시 올린다(`dart.py:415-416`).
   - 그 밖의 **모든** `Exception`(`DartAPIError`, `httpx.HTTPStatusError`, `httpx.RequestError`, `JSONDecodeError`, `RuntimeError` …)은 `logger.exception("DART API request failed (page %d), stopping with partial results", page)` 후 `break`(`dart.py:417-421`). 첫 페이지에서 실패하면 결과는 `[]` 다.
   - `rows.extend(payload.get("list") or [])`, `total_page` 비교로 종료(`dart.py:422-426`).
4. 행 → 모델(`dart.py:428-458`). 이 루프는 `try` 밖이다.

`list.json` 행 → `Disclosure` 필드:

| DART 키 | `Disclosure` 필드 | 변환 | 위치 |
|---|---|---|---|
| `rcept_no` | `rcept_no` | `item.get("rcept_no", "")` 그대로 | `dart.py:430`, `dart.py:452` |
| `rcept_no` | `url` | `DETAIL_URL.format(rcept_no=…)` | `dart.py:431`, `dart.py:447` |
| `rcept_no` | `id` | `"dart:" + md5(url)[:12]`(`base.py:202`) | — |
| `rcept_dt` | `published_at` | `strptime("%Y%m%d").replace(tzinfo=KST)` → **접수일 00:00 KST**. `ValueError`/`TypeError` 면 `datetime.now(KST)` | `dart.py:432-440` |
| `report_nm` | `title` | `str(… or "").strip()` (뒤 공백 덩어리 제거, `dart.py:442`) | `dart.py:443`, `dart.py:446` |
| `report_nm` | `disclosure_type` | `title` 과 같은 값 | `dart.py:450` |
| `report_nm` | `is_correction` | `is_correction(report_nm)` — `[기재정정]`·`[첨부정정]`·`[첨부추가]`·`[정정]` 접두(`schemas.py:12`, `schemas.py:25-32`) | `dart.py:456` |
| `corp_name` | `company` | `item.get("corp_name", "")` 그대로(strip 없음, `None` 처리 없음) | `dart.py:448` |
| `stock_code` | `ticker` | `item.get("stock_code", "")` 그대로(strip 없음, `None` 처리 없음). 비상장사는 빈 값 | `dart.py:449` |
| `corp_code` | `corp_code` | `item.get("corp_code") or ""` | `dart.py:453` |
| `corp_cls` | `corp_cls` | `item.get("corp_cls") or ""` | `dart.py:454` |
| `rm` | `rm` | `item.get("rm") or ""` | `dart.py:455` |
| `flr_nm`(공시 제출인) | — | 버린다 | — |
| — | `source` | `NewsSource.DART` | `base.py:203` |
| — | `collected_at` | 모델 기본값 지금 KST | `schemas.py:82` |

시간대에 관한 설계 제약: DART `rcept_dt` 에는 시각이 없어 `published_at` 은 **접수일 자정 KST** 다(`dart.py:435-437`). tz 를 붙이는 이유는 naive 로 두면 소비자의 `timestamptz` 컬럼에서 9시간 밀리기 때문이다(`dart.py:436-437`, `CLAUDE.md:19-20`). 소비자 쪽 주의: 이 값을 "시장에 알려진 시각"으로 쓰면 장 마감 뒤 공시가 그날 장 시작 전에 알려진 것처럼 보인다(룩어헤드). 같은 날 안의 순서는 `rcept_no` 로 정한다(`queries.py:129-130`).

5. `logger.info("DART: collected %d disclosures (%s ~ %s)", …)`(`dart.py:460`), 반환(`dart.py:461`).

### 4.6 `fetch_companies` → `_fetch_zip` → `parse_corp_code_xml`

1. `_fetch_zip(f"{base_url}/corpCode.xml", {}, "corpCode")`(`dart.py:305`).
2. `_fetch_zip`(`dart.py:316-336`): 키 없음 → `DartQuotaExceededError`. 키마다 `fetch(url, params={"crtfc_key": key, **params})`(`dart.py:321`). 본문이 `PK` 로 시작하면 zip 으로 보고 바이트를 반환(`dart.py:322-324`). 아니면 정규식으로 `<status>(\d+)</status>`·`<message>(.*?)</message>`(DOTALL)를 뽑는다(`dart.py:325-326`). 못 찾으면 상태는 `"?"`, 메시지는 `""`(`dart.py:327-328`). 메시지는 `_decode` 로 푼다. `013` → `None`(`dart.py:330-331`), `020` 이 아니면 `DartAPIError(f"DART {what} error: {status} {message}")`(`dart.py:332-333`), 모두 020 이면 `DartQuotaExceededError`(`dart.py:334-336`).
3. `None`(013)이면 `DartAPIError("DART corpCode error: 013 no data")`(`dart.py:306-307`) — 회사 목록이 비는 건 오류로 본다.
4. `parse_corp_code_xml(content)`(`dart.py:308`):

| `corpCode.xml` `<list>` 자식 | `Company` 필드 | 변환 |
|---|---|---|
| `corp_code` | `corp_code` | strip, 없으면 `""` |
| `corp_name` | `name` | strip, 없으면 `""` |
| `stock_code` | `stock_code` | strip. **비면(공백 한 칸 포함) 그 행을 버린다** — 비상장사 |
| `corp_eng_name` | `eng_name` | strip, 없으면 `""` |
| `modify_date` | `modify_date` | strip, 없으면 `""`. `CompanyDirectory.resolve` 가 동명 회사 중 최신을 고르는 키(`companies.py:97-101`) |

`Company` 는 frozen 모델이다(`schemas.py:102`). 결과는 `load_companies` 가 프로세스 메모리에 24시간 둔다(`companies.py:26`, `companies.py:114-121`). 규모: zip 약 3.6MB, XML 30MB, 회사 12만 곳 중 상장 약 4천 곳(`dart.py:301`).

### 4.7 `fetch_document` → `_fetch_zip` → `_unzip_document`

1. `_fetch_zip(f"{base_url}/document.xml", {"rcept_no": rcept_no}, "document")`(`dart.py:344-346`). `rcept_no` 형식은 여기서 검사하지 않는다(`queries.disclosure_text` 가 14자리 숫자를 먼저 검사한다, `queries.py:139-140`).
2. `None`(013, 없는 접수번호) → `[]`(`dart.py:347`). 방금 접수돼 파일이 아직 없으면 DART 는 `014` 를 주고 이는 `DartAPIError` 다(`cli.py:407`, `CHANGELOG.md:95-96`).
3. `_unzip_document`(`dart.py:350-365`): zip 의 항목 순서대로, 디렉터리는 건너뛰고(`dart.py:354-355`), 바이트를 `_decode`(`dart.py:356`) 한다.

| zip 항목 | `DisclosureDocument` 필드 | 변환 |
|---|---|---|
| (인자) | `rcept_no` | 요청한 값 그대로(`dart.py:359`) |
| `info.filename` | `filename` | 그대로(`dart.py:360`) |
| 파일 바이트 | `html` | `_decode`: UTF-8 → cp949 → UTF-8(replace)(`dart.py:121-128`, `dart.py:361`) |
| 파일 바이트 | `text` | `_html_to_text(html)`(`dart.py:362`, `dart.py:89-95`) |

`text` 는 표 구조를 보존하지 않는다 — 셀마다 줄이 바뀐다(`tests/test_dart_extras.py::TestFetchDocument::test_unzips_and_extracts_text`: `"신규시설투자\n1,000억원"`).

## 5. 함수·클래스별 상세

### 5.1 `DartQuotaExceededError` — `dart.py:46-53`

- `Exception` 직속. 추가 속성 없음(메시지만).
- 용도: "그 기간에 공시가 없었다(013, 빈 리스트)"와 "한도 때문에 못 가져왔다"를 구분한다(`dart.py:49-52`). 관용 경로에서도 삼키지 않는다(`dart.py:415-416`).
- 실제로는 키가 하나도 없을 때도 쓰인다(`dart.py:211`, `dart.py:317`).

### 5.2 `DartAPIError` — `dart.py:56-63`

- `Exception` 직속. 메시지 형식은 `"DART API error: <status> <message>"`(`dart.py:239`) 또는 `"DART <what> error: <status> <message>"`(`dart.py:333`, `dart.py:307`).
- `status` 를 따로 속성으로 두지 않는다 — 호출부가 상태 코드로 분기하려면 메시지를 파싱해야 한다(테스트는 `match="010"` 처럼 메시지로 확인한다).

### 5.3 `_add_months(day, months)` — `dart.py:66-70`

- `month_index = day.month - 1 + months`; `year = day.year + month_index // 12`; `month = month_index % 12 + 1`; 일은 `min(day.day, monthrange(year, month)[1])` 로 자른다.
- 예: 1/31 + 3 → 4/30; 11/30 + 3 → 다음 해 2/28(평년)·2/29(윤년).
- 음수 `months` 도 파이썬의 내림 나눗셈 덕에 맞게 동작하지만 호출부는 양수(3)만 쓴다.
- `date.max` 근처면 `ValueError`(연도 > 9999).

### 5.4 `quarter_ranges(start, end)` — `dart.py:73-86`

- `strptime(…, "%Y%m%d")` 로 파싱(`dart.py:79-80`) — 형식이 다르면 `ValueError`. `"2026-01-01"` 같은 입력은 여기서 막힌다.
- 루프(`dart.py:82-85`): `stop = min(_add_months(cursor, 3) - 1일, finish)`, 구간 추가, `cursor = stop + 1일`.
- 결과 구간들은 겹치지 않고 빈틈이 없다. 각 구간의 길이는 "달력 3개월 - 1일" 이하다(예: 1/31~4/29, `tests/test_dart_extras.py::TestQuarterRanges::test_month_end_overflow_is_clamped`).
- `start > end` → 루프가 돌지 않아 `[]`(`::test_empty_when_reversed` 가 이 동작을 고정한다). `start == end` → 하루짜리 구간 하나.
- 왜 90일 고정이 아닌가: 2월이 낀 구간에서 DART 의 "100 corp_code가 없는 경우 검색기간은 3개월만 가능합니다" 오류가 났다(`dart.py:35-37`).

### 5.5 `_html_to_text(markup)` — `dart.py:89-95`

- `BeautifulSoup(markup, "lxml")` — lxml 의 HTML 파서. DART 원문은 HTML 또는 DART 고유 XML(대문자 태그)인데, HTML 파서가 둘 다 관대하게 읽는다.
- `style`·`script`·`head` 를 통째로 지운다(`dart.py:91-92`) — `<title>` 도 사라진다.
- `get_text("\n")` → 줄마다 `[ \t ]+` 를 공백 하나로 접고 strip → 빈 줄 제거 → `"\n"` 으로 잇는다(`dart.py:93-95`).
- 접지 않는 공백: 전각 공백 `　`, 폭 없는 공백 `​` 등은 그대로 남는다.
- 예외를 내지 않는다(빈 문자열이면 `""`).

### 5.6 `parse_corp_code_xml(content)` — `dart.py:98-118`

- `content[:2] == b"PK"` 면 zip 으로 열어 **첫 번째 항목**을 읽는다(`dart.py:100-102`). 빈 zip 이면 `IndexError`, 깨진 zip 이면 `zipfile.BadZipFile`.
- 파서: `huge_tree=True`(30MB 라 libxml2 기본 한도를 넘는다), `resolve_entities=False`(엔티티 확장 끔 — 엔티티 폭탄 방지), `no_network=True`(`dart.py:103-104`).
- `etree.fromstring(content, parser).iter("list")` — 깊이와 무관하게 `<list>` 요소 전부(`dart.py:106`).
- 각 `<list>` 의 자식 `{tag: (text or "").strip()}`(`dart.py:107`). 같은 태그가 둘이면 마지막 값이 이긴다.
- `row.get("stock_code")` 가 참일 때만 추가(`dart.py:108`). DART 는 비상장사에 공백 한 칸을 주는데 strip 으로 빈 값이 되어 걸러진다(`tests/conftest.py:34` 의 `다코`).
- XML 문법 오류 → `lxml.etree.XMLSyntaxError`. `Company` 필드가 모두 `str` 이라 `ValidationError` 는 사실상 나지 않는다.

### 5.7 `_decode(raw)` — `dart.py:121-128`

- 순서대로 `utf-8`, `cp949` 로 엄격하게 풀어 본다. 둘 다 실패하면 `utf-8` + `errors="replace"`(`U+FFFD`)로 푼다.
- 주석(`dart.py:122`): 원문 `<meta>` 는 euc-kr 이라 적혀 있어도 실제 바이트는 UTF-8 인 경우가 많다 — 그래서 메타 선언을 믿지 않고 UTF-8 을 먼저 시도한다.
- cp949 는 euc-kr 의 상위집합이라 euc-kr 원문도 풀린다.
- 예외를 내지 않는다.

### 5.8 `class DartScraper(BaseScraper)` — `dart.py:131-461`

#### 클래스 속성 — `dart.py:132-144`

§3.2 표 참고. `min_delay = max_delay = 0.0` 이라 `BaseScraper._throttle` 은 자지 않는다(`base.py:113-115`). 테스트 픽스처가 `BaseScraper` 의 지연을 0 으로 패치해도 `DartScraper` 는 이미 0 이다.

#### `__init__(self, api_key)` — `dart.py:146-161`

1. `super().__init__()`(`dart.py:152`) — 클라이언트 상태 초기화.
2. `install_log_masking()`(`dart.py:156`) — `httpx`, `httpcore` 와 그 하위 로거, 이 패키지의 `base`·`dart` 로거에 `SecretMaskingFilter` 를 **한 번만** 건다(`redact.py:107-112`). import 시점이 아니라 여기서 하는 이유: 라이브러리를 import 만 한 코드의 로깅을 바꾸지 않으려고(`dart.py:155`). 전역 부작용이다 — 프로세스의 httpx 로그 전체에 필터가 걸린다(값만 가리고 레코드는 버리지 않는다).
3. 키 정규화(`dart.py:157-158`): 문자열이면 `[api_key]`, 아니면 `[str(k) for k in api_key]`, 그다음 빈 값 제거. **strip 하지 않는다** — `from_env` 만 strip 한다(§7 N-2). `None` 을 넘기면 반복할 수 없어 `TypeError`.
4. `self.api_key`(`dart.py:160`) — 첫 키 또는 `""`. 이후 `api_keys` 를 바꿔도 따라가지 않는다.
5. `self._key_cursor = 0`(`dart.py:161`).

키가 하나도 없는 인스턴스도 만들어진다. 그 뒤 엄격 메서드는 `DartQuotaExceededError`, `scrape_disclosures` 는 경고 후 `[]` 다.

#### `from_env(cls, names=DEFAULT_KEY_ENV, env=None)` — `dart.py:163-182`

- `env` 가 `None` 이면 `os.environ`(`dart.py:174`). 테스트·doctor 는 dict 를 넘긴다(`doctor.py:83`).
- 이름 순서대로 `str(env.get(name) or "").strip()`, 빈 값 제거(`dart.py:175-176`). 예: `{"DART_API_KEY": "a", "DART_API_KEY_3": " c "}` → `["a", "c"]`(`tests/test_dart_extras.py::TestFromEnv::test_collects_keys_in_order`).
- 하나도 없으면 `ValueError("DART API key not configured (checked: …). Get a free key at https://opendart.fss.or.kr/ (인증키 신청) and set DART_API_KEY.")`(`dart.py:177-181`). 키 없이 조용히 빈 결과를 내는 스크레이퍼를 만들지 않으려는 것이다(`dart.py:171-172`).
- `names` 에 문자열 하나를 넘기면 글자 단위로 돈다(§7 N-1).

#### `_next_key(self)` — `dart.py:184-187`

- `api_keys[_key_cursor % len(api_keys)]` 를 돌려주고 커서를 1 올린다. 키가 없으면 `ZeroDivisionError` — 호출부가 먼저 막는다(`dart.py:210`, `dart.py:316`).

#### `scrape_news(self)` — `dart.py:189-190`

- 항상 `[]`. 추상 메서드를 채우기 위한 것이다.

#### `search_disclosures(...)` — `dart.py:192-242`

§4.3 참고. 경계:

- `page_count` 범위(DART 문서상 1~100)를 검사하지 않는다. `doctor` 는 `page_count=1` 로 부른다(`doctor.py:93`).
- 날짜 형식·순서를 검사하지 않는다 — DART 가 오류 상태(예: 100)를 주면 `DartAPIError`.
- `corp_code` 없이 3개월 넘는 구간이면 DART 가 100 을 주고 `DartAPIError` 다. 이 메서드는 분할하지 않는다.
- 반환 dict 는 DART 원본이다(013 만 정규화). 호출부가 `status` 를 다시 볼 필요는 없다.

#### `search_disclosures_all(...)` — `dart.py:244-267`

§4.4 참고. `corp_code` 를 받지 않으므로 회사별 다페이지 백필은 `search_disclosures` 를 직접 돌리거나 `scrape_disclosures(corp_code=…)` 를 써야 한다(§7 N-5).

#### `search_disclosures_range(...)` — `dart.py:269-296`

§4.4 참고. 빈 시퀀스(`corp_cls=[]`)를 주면 시장 목록이 비어 요청 없이 `[]` 다. `start > end` 도 요청 없이 `[]` 다(§7 L-1).

#### `fetch_companies(self)` — `dart.py:298-308`

§4.6 참고. 엄격 경로: 013 도 `DartAPIError`.

#### `_fetch_zip(self, url, params, what)` — `dart.py:310-336`

§4.6 의 2단계 참고. 추가:

- zip 판정은 첫 두 바이트(`PK`)뿐이다. 성공 본문을 검증하지 않는다 — 잘린 zip 은 이후 `zipfile.BadZipFile` 로 드러난다.
- 정규식은 바이트 패턴이다(`rb"…"`). 메시지가 여러 줄이어도 `re.S` 로 잡는다.
- `params` 가 `crtfc_key` 를 담고 있으면 `**params` 가 뒤라 그 값이 이긴다(`dart.py:321`). 지금 호출부는 그런 값을 넘기지 않는다.

#### `fetch_document(self, rcept_no)` — `dart.py:338-347`

§4.7 참고.

#### `_unzip_document(rcept_no, content)` — `dart.py:349-365`

- `@staticmethod`. zip 을 메모리에서 연다(`io.BytesIO`). 파일 하나를 통째로 읽는다(`archive.read(info)`) — 압축 해제 크기 상한이 없지만 원천이 DART 라 실질 위험은 낮다.
- 디렉터리 항목은 건너뛴다(`dart.py:354-355`).
- 파일명은 zip 이 준 그대로다. DART 파일명은 접수번호 기반 ASCII 라(`tests/test_dart_extras.py:147` 의 `20260915800820.xml`) 인코딩 문제는 없다.

#### `scrape_disclosures(...)` — `dart.py:367-461`

§4.5 참고. 추가 경계:

- `bgn_de` 만 주면 `end_de` 는 오늘, `end_de` 만 주면 `bgn_de` 는 어제다. `end_de="20200101"` 만 주면 `bgn_de`(어제) > `end_de` 가 되어 DART 가 오류를 줄 것이고, 관용 경로라 로그 후 `[]` 다(§7 N-4).
- 한 페이지 실패는 "그 페이지를 건너뛰고 계속"이 아니라 "**거기서 멈추고** 지금까지 모은 것을 반환"이다(`dart.py:388-392`, `dart.py:421`).
- `DartQuotaExceededError` 가 2페이지 이후에 나면 앞 페이지의 행도 버려진다(반환이 아니라 예외).
- 행 매핑(`dart.py:429-458`)은 `try` 밖이라 매핑 중 예외는 관용 처리되지 않는다(§7 L-4).
- `rcept_no` 가 빈 행이 여럿이면 모두 같은 `url`·`id` 를 갖는다(`…?rcept_no=`).
- 중복 제거를 하지 않는다(§7 L-5). 폴링 중복은 `Deduplicator` 가 `rcept_no` 로 거른다(`dedup.py:20-24`).

## 6. 오류·예외 모델

### 6.1 DART 상태 코드별 동작

상태 코드 의미는 DART 개발가이드 기준이다. 이 레포에서 실측 기록이 있는 것은 `000`·`010`·`013`·`014`·`020`·`100`(코드 주석·테스트·CHANGELOG)이고 나머지는 문서 기준이다.

| 상태 | 의미 | `search_disclosures` | `_all` / `_range` | `scrape_disclosures` | `_fetch_zip`(→ `fetch_companies` / `fetch_document`) |
|---|---|---|---|---|---|
| `000` / zip | 정상 | dict 반환 | 행 누적 | `Disclosure` 로 | 바이트 → `Company` 목록 / `DisclosureDocument` 목록 |
| `013` | 조회 데이터 없음 | 빈 목록 dict(`total_page=0`) | 그 구간 0행 | 0건, 오류 아님 | `None` → `DartAPIError("…013 no data")` / `[]` |
| `020` | 요청 제한 초과 | 다음 키, 전부면 `DartQuotaExceededError` | 전파(모은 행 버림) | 전파(모은 행 버림) | 다음 키, 전부면 `DartQuotaExceededError` |
| `010`·`011`·`012`·`901` | 키 미등록·사용 불가·IP 불허·키 만료 | `DartAPIError` 즉시(다른 키를 시도하지 않음) | 전파 | **로그 후 중단, 부분/빈 결과** | `DartAPIError` |
| `014` | 파일 없음 | (해당 없음) | — | — | `DartAPIError`(방금 접수된 공시) |
| `100`·`101` | 부적절한 값·접근(예: 3개월 초과) | `DartAPIError` | 전파 | 로그 후 중단 | `DartAPIError` |
| `800`·`900` | 점검·정의되지 않은 오류 | `DartAPIError` | 전파 | 로그 후 중단 | `DartAPIError` |
| 상태 태그 없음 | 예상 밖 본문 | `data.get("status")` 가 `None` → `DartAPIError("… None None")` | 전파 | 로그 후 중단 | `"?"` → `DartAPIError("… ? ")` |

### 6.2 HTTP·파싱 수준

| 예외 | 원인 | 엄격 메서드 | `scrape_disclosures` |
|---|---|---|---|
| `httpx.HTTPStatusError` | 4xx 즉시, 429·5xx 는 3회 뒤(`base.py:138-139`). 메시지의 키는 `***` | 전파 | 로그 후 중단 |
| `httpx.RequestError` | 연결·타임아웃 3회 | 전파 | 로그 후 중단 |
| `json.JSONDecodeError`(`ValueError`) | `list.json` 이 JSON 이 아님(`dart.py:229`) | 전파 | 로그 후 중단 |
| `AttributeError` | JSON 최상위가 dict 아님(`dart.py:230`) | 전파 | 로그 후 중단 |
| `zipfile.BadZipFile` / `IndexError` | 깨진·빈 zip(`dart.py:101-102`, `dart.py:352`) | 전파 | — |
| `lxml.etree.XMLSyntaxError` | `corpCode.xml` 문법 오류(`dart.py:106`) | 전파 | — |
| `pydantic.ValidationError` | 행에 `null` 이 섞임(`dart.py:445-457`) | — | **전파**(관용 처리 밖) |
| `ValueError` | `from_env` 키 없음(`dart.py:177-181`), `quarter_ranges` 날짜 형식(`dart.py:79-80`) | — | — |

### 6.3 호출부가 보는 것

- **CLI**(`cli.py:399-409`): `ValueError` → 종료 코드 2, `DartAPIError`·`DartQuotaExceededError` → 종료 코드 1, 한 줄 메시지. `httpx` 예외는 잡지 않아 트레이스백이다. `krx-news dart` 는 관용 경로를 타므로 DART 오류가 대부분 "조건에 맞는 공시가 없습니다"(`cli.py:198-199`)와 종료 코드 0 으로 끝난다(§7 M-1). `krx-news doc` 은 엄격 경로라 `014` 가 종료 코드 1 이다(`tests/test_cli_mcp.py::test_cli_dart_api_error_is_one_line`).
- **MCP**(`mcp_server.py:85-88`): `ValueError`·`DartAPIError`·`DartQuotaExceededError` → `ToolError(str(e))`(모델이 읽는다). 그 밖은 SDK 가 메시지를 숨긴다. 키 없음은 `_MISSING_KEY` 안내(`mcp_server.py:43-46`, `mcp_server.py:74-75`).
- **doctor**(`doctor.py:91-105`): 엄격 `search_disclosures` 를 써서 010 → "DART 가 거절했습니다", 020 → "한도를 다 썼습니다", 그 밖 → "닿지 못했습니다". 013 은 성공으로 친다(`tests/test_doctor.py::test_all_good`).
- **easy**(`easy.py:95-157`): 예외를 그대로 올린다. `from_env` 의 `ValueError` 가 키 안내 역할을 한다(`tests/test_easy.py::test_get_disclosures_without_key_explains_how_to_get_one`).

## 7. 리뷰 소견

설계 제약(결함으로 보지 않음): 엄격/관용 이원화(`CLAUDE.md:25`), DART throttle 0(`dart.py:135-144`), 013 을 오류가 아닌 빈 결과로 보는 것(`dart.py:235`), `published_at` 이 접수일 자정 KST 인 것(DART 가 시각을 주지 않는다), 키를 URL 쿼리로만 보낼 수 있어 가리기로 대응하는 것.

### M-1 (Medium) 한 번 부르고 끝나는 진입점(CLI `dart`, MCP `recent_disclosures`, `easy.get_disclosures`)이 관용 경로를 타서 DART 오류가 "공시 없음"으로 보인다 — CONFIRMED

- 위치: `dart.py:417-421`(관용 처리), 이를 부르는 `queries.py:114-116`·`queries.py:121`; 진입점 `cli.py:180-188`, `mcp_server.py:117-126`, `easy.py:119-128`.
- 문제: `scrape_disclosures` 는 폴링용으로 일부러 관용적이다. 그런데 `queries.recent_disclosures` 가 일회성 조회에도 이 메서드를 쓴다. 키 오류(010)·점검(800)·HTTP 5xx 가 첫 페이지에서 나면 결과가 `[]` 가 되고, 중간 페이지에서 나면 잘린 목록이 완전한 목록처럼 돌아온다. 레포 방침 "조용한 0건보다 예외"(`CLAUDE.md:22`)와 어긋나고, MCP `expected_errors` 의 `DartAPIError` 분기(`mcp_server.py:87`)는 이 경로에서는 절대 걸리지 않는다.
- 실패 시나리오(추적함): 잘못된 키로 `krx-news dart` → `search_disclosures` 가 `DartAPIError("DART API error: 010 등록되지 않은 키입니다.")`(`dart.py:239`) → `scrape_disclosures` 가 잡아 `logger.exception` 후 `break`(`dart.py:417-421`) → `[]` → `recent_disclosures` 가 `[]` → CLI 가 "조건에 맞는 공시가 없습니다." 출력, 종료 코드 0(`cli.py:198-200`). stderr 에는 로깅 lastResort 로 트레이스백이 찍히지만 종료 코드와 본문은 성공이다. MCP 에서는 모델이 `[]` 를 받아 "공시가 없다"고 답한다. 회사 10개 회사별 검색 중 하나가 실패하면 그 회사 공시만 빠진다.
- 제안(관용 기본값은 유지하고, 일회성 호출부만 엄격을 고른다 — 엄격/관용 구분을 섞지 않고 명시적으로 고르게 하는 방식):

```python
# dart.py -- before
            except DartQuotaExceededError:
                raise
            except Exception:  # noqa: BLE001 - lenient by design, see docstring
                logger.exception(...)
                break
# dart.py -- after (시그니처에 strict: bool = False 추가)
            except DartQuotaExceededError:
                raise
            except Exception:  # noqa: BLE001 - lenient by design, see docstring
                if strict:
                    raise
                logger.exception(...)
                break

# queries.py -- recent_disclosures(..., strict: bool = True) 로 받아
#   dart.scrape_disclosures(..., strict=strict)
# cli.py watch_once 는 폴링이므로 recent_disclosures(..., strict=False)
```

대안: 행→`Disclosure` 매핑을 `_to_disclosure(item)` 으로 떼어 내고 `queries` 가 엄격한 `search_disclosures` 페이지 루프 + 이 매핑을 쓰게 한다. 어느 쪽이든 `CLAUDE.md:25` 의 구분을 어떻게 표현할지는 메인테이너가 정한다.

### M-2 (Medium) 한 인스턴스를 동시에 쓰면 살아 있는 키가 있어도 `DartQuotaExceededError` 가 난다 — CONFIRMED(동시 사용 전제)

- 위치: `dart.py:184-187`, `dart.py:214-216`, `dart.py:320-321`.
- 문제: 한 호출은 "`n` 번 연속으로 `_next_key()` 를 부르면 모든 키를 한 번씩 거친다"는 가정에 기댄다. 커서는 인스턴스 공유라 다른 코루틴이 사이에 끼면 이 가정이 깨진다.
- 실패 시나리오(추적함): 키 `[k0, k1]`, `k0` 은 소진(020), `k1` 은 정상. `asyncio.gather(dart.search_disclosures(...A), dart.search_disclosures(...B))`:
  1. A: `_next_key()` → `k0`(cursor 0→1), await.
  2. B: `_next_key()` → `k1`(cursor 1→2), await → 000, 반환.
  3. A: 020 → 두 번째 반복 `_next_key()` → `k0`(2 % 2 = 0, cursor 3) → 020 → 반복 끝 → `DartQuotaExceededError("all 2 configured DART key(s) exhausted…")`.
  
  `k1` 이 살아 있는데 백필이 "한도 소진"으로 멈춘다. `fetch_document` 를 `gather` 로 여러 건 받을 때도 같다. 라이브러리 안의 호출부는 모두 순차라 지금은 일어나지 않는다(`queries.py:113-117`).
- 제안(호출마다 시작 위치를 잡아 두고 그 기준으로 돈다. 소진 키를 기억하면 낭비 요청도 줄어든다):

```python
# before
for _ in range(len(self.api_keys)):
    params = {"crtfc_key": self._next_key(), ...}
# after
n = len(self.api_keys)
start = self._key_cursor
self._key_cursor += 1                      # 다음 호출은 다음 키부터(분산 유지)
for i in range(n):
    params = {"crtfc_key": self.api_keys[(start + i) % n], ...}
```

`_fetch_zip` 도 같은 방식으로 바꾼다.

### L-1 (Low) `search_disclosures_range` 가 뒤바뀐 구간·빈 시장 목록에 요청 없이 `[]` 를 돌려준다 — CONFIRMED

- 위치: `dart.py:285-296`, `dart.py:82`.
- 문제: 엄격 경로(백필용)인데 `bgn_de > end_de` 또는 `corp_cls=[]` 이면 오류 없이 0행이다. `quarter_ranges` 의 `[]` 동작은 테스트가 고정하고 있으므로(`tests/test_dart_extras.py::TestQuarterRanges::test_empty_when_reversed`) 검사는 `search_disclosures_range` 쪽에 둔다.
- 실패 시나리오: `await dart.search_disclosures_range(bgn_de="20261231", end_de="20160101")`(인자 순서 실수) → 요청 0건, `[]` → 10년 백필이 "공시 없음"으로 적재된다.
- 제안:

```python
# search_disclosures_range 앞부분에 추가
if bgn_de > end_de:
    raise ValueError(f"bgn_de {bgn_de} is after end_de {end_de}")
if not classes:
    raise ValueError("corp_cls must not be an empty sequence; pass None for all markets")
```

### L-2 (Low) 키가 없을 때 엄격 메서드가 `DartQuotaExceededError` 를 낸다 — CONFIRMED

- 위치: `dart.py:210-211`, `dart.py:316-317`.
- 문제: "한도 소진"과 "키 미설정"은 대응이 다르다(내일 다시 vs 지금 키 넣기). 한도 예외를 잡아 다음 날로 미루는 오케스트레이터는 키 설정 실수를 영원히 "한도"로 본다.
- 실패 시나리오: `DartScraper(os.getenv("DART_API_KEY", ""))` 로 만든 뒤 `search_disclosures_range(...)` → `DartQuotaExceededError("no DART API key configured")` → 상위가 "오늘 한도 소진, 내일 재시도"로 처리.
- 제안: 키 없음은 생성 시점에 막거나(엄격 메서드에서) 설정 오류로 올린다.

```python
# before
if not self.api_keys:
    raise DartQuotaExceededError("no DART API key configured")
# after
if not self.api_keys:
    raise ValueError("no DART API key configured; set DART_API_KEY or pass api_key")
```

`ValueError` 는 CLI(종료 코드 2)·MCP(`ToolError`)가 이미 사용자 메시지로 다룬다. 단, `DartQuotaExceededError` 로 이걸 잡던 소비자가 있으면 동작이 바뀌므로 CHANGELOG 에 적는다.

### L-3 (Low) `rcept_dt` 를 읽지 못하면 수집 시각으로 채운다 — PLAUSIBLE

- 위치: `dart.py:439-440`.
- 문제: 접수일을 모르면 "지금"으로 채운다. 백필 결과가 백테스트 입력이라는 방침(`CLAUDE.md:19-20`)에서 지어낸 시각은 틀린 시각보다 찾기 어렵다. DART 가 `rcept_dt` 를 빠뜨리는 일은 드물 것이다.
- 실패 시나리오: 2016년 구간 백필 중 한 행의 `rcept_dt` 가 비면 그 공시의 `published_at` 이 백필을 돌린 날 자정이 아니라 **그 순간**(시각 포함)으로 적재된다.
- 제안: 관용 경로이므로 행을 버리고 경고를 남긴다.

```python
# before
except (ValueError, TypeError):
    published_at = datetime.now(tz=KST)
# after
except (ValueError, TypeError):
    logger.warning("DART row %s has no valid rcept_dt %r, skipped", rcept_no, rcept_dt)
    continue
```

### L-4 (Low) 행 매핑이 관용 처리 밖이고 `None` 처리가 필드마다 다르다 — PLAUSIBLE

- 위치: `dart.py:430`, `dart.py:448-449` 대 `dart.py:453-455`.
- 문제: `corp_code`·`corp_cls`·`rm` 은 `or ""` 로 `null` 을 막지만 `rcept_no`·`corp_name`·`stock_code` 는 `item.get(key, "")` 라 키가 있고 값이 `null` 이면 `None` 이 그대로 들어간다. `Disclosure.company`·`ticker`·`rcept_no` 는 `str` 이라 `ValidationError` 가 나고, 이 루프는 `try` 밖이라 관용 경로 전체가 예외로 끝난다(이미 받은 다른 행도 잃는다).
- 실패 시나리오: DART 가 어떤 행에 `"stock_code": null` 을 주면(비상장·기타법인 행의 표기가 바뀌는 경우) 폴링 루프가 `ValidationError` 로 죽는다.
- 제안:

```python
# before
company=item.get("corp_name", ""),
ticker=item.get("stock_code", ""),
# after
company=str(item.get("corp_name") or "").strip(),
ticker=str(item.get("stock_code") or "").strip(),
```

`rcept_no` 도 같은 방식으로(`dart.py:430`). strip 은 DART 가 비상장에 공백 한 칸을 주는 `corpCode.xml` 관행(`tests/conftest.py:34`)이 `list.json` 에도 있을 경우에 대비한다(이 경우는 확인하지 못했다).

### L-5 (Low) 페이지를 넘기는 동안 새 공시가 들어오면 같은 행이 두 번 나온다 — PLAUSIBLE

- 위치: `dart.py:259-267`, `dart.py:409-426`; 전체 시장 경로 `queries.py:121`(회사별 경로는 `queries.py:117` 에서 `rcept_no` 로 중복 제거한다).
- 문제: DART 기본 정렬이 최신순이면(§4.1, 문서 기준) 페이지 1 을 받은 뒤 새 공시 하나가 접수될 때 모든 행이 한 칸씩 밀려 페이지 1 의 마지막 행이 페이지 2 의 첫 행으로 다시 온다. 장중 전체 시장 스캔은 하루 5~15페이지라(`queries.py:21-23`) 그 사이 접수가 흔하다.
- 실패 시나리오: 장중 `krx-news dart --json` → 같은 `rcept_no` 가 두 줄. `search_disclosures_all` 로 적재하는 백필은 오늘을 포함하면 같은 행을 두 번 넣는다.
- 제안: 두 메서드에서 `rcept_no` 로 거른다.

```python
seen: set[str] = set()
for row in payload.get("list") or []:
    key = row.get("rcept_no")
    if key and key in seen:
        continue
    seen.add(key)
    rows.append(row)
```

### N-1 (Nit) `from_env(names="MY_KEY")` 가 글자 단위로 돈다 — CONFIRMED

- 위치: `dart.py:165`, `dart.py:175`.
- `str` 도 `Sequence[str]` 라 타입 검사를 통과한다. `from_env("MY_DART_KEY")` → `M`, `Y`, `_` … 환경변수를 찾고 `ValueError("… (checked: M, Y, _, D, …)")`.
- 제안: `if isinstance(names, str): names = (names,)`.

### N-2 (Nit) 생성자가 키를 strip 하지 않는다 — CONFIRMED

- 위치: `dart.py:157-158`(`from_env` 는 strip, `dart.py:175`).
- `DartScraper(" abc\n")`(파일에서 읽은 키) → 공백 섞인 키로 요청 → DART `010` → 엄격 경로는 `DartAPIError`, 관용 경로는 `[]`(M-1).
- 제안: `keys = [k.strip() for k in keys]`.

### N-3 (Nit) `parse_corp_code_xml` 이 zip 의 첫 항목을 XML 로 가정한다 — CONFIRMED

- 위치: `dart.py:102`.
- 빈 zip 이면 `IndexError`, 첫 항목이 XML 이 아니면 `XMLSyntaxError`. DART 는 `CORPCODE.xml` 하나만 준다.
- 제안: `name = next(n for n in archive.namelist() if n.lower().endswith(".xml"))` 와 없을 때 `DartAPIError`.

### N-4 (Nit) `scrape_disclosures` 의 기본 날짜가 한쪽만 주면 뒤집힐 수 있다 — CONFIRMED(DART 응답은 미확인)

- 위치: `dart.py:404-405`.
- `scrape_disclosures(end_de="20200101")` → `bgn_de` = 어제(예: `20261206`) > `end_de`. DART 오류 → 관용 경로 `[]`.
- 제안: 한쪽만 주면 `ValueError`, 또는 문서에 "둘 다 주거나 둘 다 생략"을 적는다.

### N-5 (Nit) `search_disclosures_all`·`_range` 에 `corp_code` 가 없다 — CONFIRMED

- 위치: `dart.py:244-250`, `dart.py:269-275`.
- 회사별 검색은 3개월 제한이 없어(`dart.py:225`) 백필에 가장 싼 경로인데, 엄격 다페이지 헬퍼가 이를 받지 않는다. 엄격하게 회사별 10년을 받으려면 `search_disclosures` 페이지 루프를 직접 짜야 한다.
- 제안: `search_disclosures_all(..., corp_code: str | None = None)` 을 받아 그대로 넘긴다. `_range` 는 `corp_code` 가 있으면 분할하지 않는다.

### 점검했고 문제없는 것

- 020 만 다음 키로 넘기고 그 밖의 상태는 즉시 올리는 엄격성(`dart.py:238-239`, `dart.py:332-333`).
- 013 을 오류가 아닌 빈 결과로 정규화(`dart.py:234-236`)하고 `total_page=0` 으로 페이지 루프를 끝내는 것.
- 관용 경로에서도 `DartQuotaExceededError` 는 올린다(`dart.py:415-416`).
- 기본 날짜를 KST 로 계산(`dart.py:402`).
- `published_at` 에 KST tz 를 붙인다(`dart.py:438`).
- `report_nm` 뒤 공백 제거와 `is_correction` 판정이 같은 정리된 값을 쓴다(`dart.py:443`, `dart.py:456`).
- `quarter_ranges` 의 달력 월 분할과 말일 처리(`dart.py:66-86`), 구간 사이 빈틈·겹침 없음.
- `corpCode.xml` 파싱의 엔티티 확장 끔·네트워크 끔(`dart.py:104`), 비상장(공백 종목코드) 제외(`dart.py:107-108`).
- `_decode` 의 UTF-8 우선 판정(실제 바이트 기준).
- 키 마스킹: 생성자에서 한 번만 필터 설치(`redact.py:111`), HTTP 예외 메시지 가림(`base.py:136`).
- 키를 `from_env` 에서 strip 하고 빈 값을 버린다(`dart.py:175-176`).
- 엄격 경로들이 HTTP 오류·JSON 오류를 삼키지 않는다.

## 8. 테스트 커버리지

| 동작 | 테스트 |
|---|---|
| `quarter_ranges` 분기 단위·말일 넘침·하루·뒤집힘 | `tests/test_dart_extras.py::TestQuarterRanges::test_splits_year_into_calendar_quarters`, `::test_month_end_overflow_is_clamped`, `::test_single_day`, `::test_empty_when_reversed` |
| `from_env` 순서·strip·키 없음 | `tests/test_dart_extras.py::TestFromEnv::test_collects_keys_in_order`, `::test_raises_without_keys`; 안내 문구 `tests/test_cli_mcp.py::test_cli_dart_without_key_explains`, `tests/test_easy.py::test_get_disclosures_without_key_explains_how_to_get_one`, `tests/test_doctor.py::test_no_keys_is_not_a_failure_but_explains` |
| 단일 키 별칭 | `tests/test_scrapers.py::TestDartScraperMultiKeyAndRawSearch::test_single_key_still_works_via_api_key_alias` |
| 마스킹 필터 설치(한 번·httpcore 하위 로거) | `tests/test_dart_extras.py::TestKeyNeverLogged::test_filter_installed_once`, `::test_httpcore_child_logger_masks_key`, `::test_every_existing_httpcore_logger_is_masked`, `::test_httpx_request_log_masks_key` |
| `search_disclosures` 원본 반환·020 다음 키·전부 020·010 | `tests/test_scrapers.py::TestDartScraperMultiKeyAndRawSearch::test_search_disclosures_returns_raw_payload`, `::test_rate_limited_key_falls_through_to_next`, `::test_all_keys_rate_limited_raises_quota_exceeded`, `::test_other_error_status_raises_dart_api_error`; doctor 경로 `tests/test_doctor.py::test_all_good`(013), `::test_broken_dart_key_fails`(010), `::test_quota_exhausted_is_reported`(020) |
| `search_disclosures` HTTP 404 → 예외, 키 가림 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_http_status_error_message_masks_key` |
| `search_disclosures` 전송 오류 재시도 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_request_error_retry_log_masks_key` |
| `search_disclosures_all` 다페이지 | `tests/test_scrapers.py::TestDartScraperMultiKeyAndRawSearch::test_search_disclosures_all_walks_every_page` |
| `search_disclosures_range` 구간×시장·단일 문자열 | `tests/test_dart_extras.py::TestSearchDisclosuresRange::test_loops_spans_and_classes`, `::test_single_class_string` |
| `fetch_companies` 상장사만·필드·010·020 로테이션·캐시 | `tests/test_companies.py::test_fetch_companies_keeps_listed_only`, `::test_fetch_companies_raises_on_error_status`, `::test_fetch_companies_rotates_key_on_quota`, `::test_load_companies_downloads_once_per_day` |
| `parse_corp_code_xml`(오프라인) | `tests/test_companies.py` 의 `directory` 픽스처(`CompanyDirectory.from_corp_code_xml`)를 쓰는 `test_resolve_*` 전부 |
| `fetch_document` 압축 해제·텍스트·013·020 로테이션·010 | `tests/test_dart_extras.py::TestFetchDocument::test_unzips_and_extracts_text`, `::test_unknown_rcept_no_returns_empty`, `::test_quota_rotates_then_raises`, `::test_other_status_raises` |
| `fetch_document` 을 쓰는 상위 경로 | `tests/test_cli_mcp.py::test_disclosure_text_truncates`, `::test_disclosure_text_missing_document_raises`, `::test_cli_doc`, `::test_cli_dart_api_error_is_one_line`(014), `::test_mcp_recent_and_read`; `tests/test_easy.py::test_read_disclosure_returns_text` |
| `scrape_disclosures` 020 전파·013 빈 결과·매핑·명시 날짜·`corp_cls` | `tests/test_scrapers.py::TestDartScraper::test_scrape_disclosures_quota_exceeded`, `::test_scrape_disclosures_no_data`, `::test_scrape_disclosures_parses_list`, `::test_scrape_disclosures_uses_explicit_date_range`, `::test_scrape_disclosures_passes_corp_cls_when_given` |
| `scrape_disclosures` 중간 오류 시 부분 결과 | `tests/test_scrapers.py::TestDartScraperMultiKeyAndRawSearch::test_scrape_disclosures_keeps_partial_results_on_mid_stream_error` |
| `scrape_disclosures` 관용 예외 로그의 키 가림 | `tests/test_dart_extras.py::TestKeyNeverLogged::test_lenient_scrape_exception_log_masks_key` |
| `rcept_no`·`corp_code`·`corp_cls`·`rm`·제목 strip·정정 | `tests/test_dart_extras.py::TestDisclosureFields::test_scrape_disclosures_keeps_dart_identifiers` |
| `rcept_no` 기준 폴링 중복 제거 | `tests/test_dart_extras.py::TestDeduplicator::test_disclosures_keyed_by_rcept_no` |
| `corp_code` 회사별 검색 | `tests/test_companies.py::test_recent_disclosures_by_name_searches_that_company`, `tests/test_cli_mcp.py::test_mcp_recent_by_company_name_over_a_year` |
| 전체 시장 경로(`corp_code` 없음) | `tests/test_companies.py::test_many_tickers_scan_the_market_instead`, `tests/test_cli_mcp.py::test_recent_disclosures_filters_and_sorts`, `::test_recent_disclosures_sends_market_code`, `::test_cli_dart_json` |
| README 예제에서의 사용 | `tests/test_readme_gallery.py::test_gallery_snippet_runs`(`DartScraper.from_env()` 를 이름공간에 넣고 실행) |

셸을 쓰지 않는 조건이라 `tests/` 전체를 열거하지 못했다. 위 표는 브리프가 지정한 파일과 `tests/test_news_sources.py`·`tests/test_readme_gallery.py` 기준이다.

테스트가 없는 분기(추가할 만한 것):

1. **`scrape_disclosures` 키 없음**(`dart.py:396-398`) — `DartScraper("")` → 경고 로그, `[]`, 요청 0건.
2. **엄격 메서드 키 없음**(`dart.py:210-211`, `dart.py:316-317`) — 지금은 `DartQuotaExceededError`. L-2 를 고치든 안 고치든 고정할 것.
3. **기본 날짜가 KST 어제~오늘인지**(`dart.py:402-405`) — `test_scrape_disclosures_passes_corp_cls_when_given` 은 기본값으로 부르지만 날짜를 확인하지 않는다. `datetime` 을 KST 08:00 으로 고정해 `bgn_de`/`end_de` 를 확인하면 UTC 회귀를 막는다.
4. **`rcept_dt` 실패 시 대체값**(`dart.py:439-440`).
5. **`published_at` 이 KST 자정**(`dart.py:438`) — `tzinfo`·`utcoffset()==9h` 를 직접 확인하는 DART 테스트가 없다(토스는 `tests/test_scrapers.py::TestTossScraper::test_parse_date_treats_naive_as_kst` 가 있다).
6. **첫 페이지 `DartAPIError` → `[]`**(`dart.py:417-421`) — 중간 페이지는 있지만 첫 페이지는 없다. M-1 을 고칠 때 엄격 플래그와 함께.
7. **`DartQuotaExceededError` 가 2페이지에서 나면 앞 페이지 행을 버리고 전파**.
8. **`_fetch_zip` 의 상태 태그 없는 본문(`"?"`)**(`dart.py:327`)과 **`fetch_companies` 013 → `DartAPIError`**(`dart.py:306-307`).
9. **`_decode` 의 cp949 분기**(`dart.py:123-127`) — `"배당".encode("cp949")` zip 으로.
10. **`_unzip_document` 의 디렉터리 건너뛰기**(`dart.py:354-355`)와 파일 여러 개 순서.
11. **`parse_corp_code_xml` 에 풀린 XML 바이트**(`dart.py:100` 거짓 분기) — docstring 이 지원한다고 적었지만 테스트는 zip 만 쓴다.
12. **동시 호출 로테이션**(M-2) — `asyncio.gather` 두 개, 첫 키 020·둘째 키 000 콜백으로 재현.
