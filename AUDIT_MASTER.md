# AUDIT_MASTER

krx-news-client 전체 감사 결과와 수정 계획이다. 구조는 [ARCHITECTURE.md](ARCHITECTURE.md) 를 본다.

- 기준 커밋: `4d2096a` (main, 2026-12-07). `path:line` 은 모두 이 커밋 기준이다.
- 방법: 정적 분석만 했다(테스트·린터·인터프리터를 돌리지 않음). 에이전트 넷이 나눠 읽었다:
  - 버그·보안
  - 성능·데드 코드
  - 구조 지도
  - 엣지 케이스 테스트 작성

  인용한 줄은 통합하면서 다시 읽어 확인했다.
- 신뢰도:
  - **CONFIRMED** 는 코드 경로를 끝까지 따라간 것이다.
  - **PLAUSIBLE** 은 외부 동작(DART 정렬 순서, 실제 크기 등)에 기대는 추정이다.
- 의도된 설계는 결함으로 치지 않았다(CLAUDE.md):
  - 서버가 아닌 라이브러리다.
  - `scrape_disclosures` 는 관용, `search_disclosures*` 는 엄격하다.
  - 토스를 우회하지 않는다.
  - 연합뉴스·네이버는 MCP 에 넣지 않고, `search` 에는 `--csv` 가 없다.
  - 요청 간 지연(throttle)을 둔다.
  - 회사 목록을 24시간 메모리에 캐시한다.

## 등급 기준

| 등급 | 기준 |
|---|---|
| Critical | 한 플랫폼 전체나 모든 호출이 동작하지 않는다 |
| High | 조용히 틀린 결과(빈 목록·누락)를 정상처럼 돌려준다. 이 레포의 첫 원칙("조용한 0건보다 예외")을 어긴다 |
| Medium | 성능·자원·보안 위험이 실제 사용에서 드러나지만 결과는 맞다. 또는 드문 입력에서 오류 종류가 틀린다 |
| Low | 드문 경계, 위생, 문서·예제 |

## 1. 치명적 버그와 엣지 케이스

### [Critical] C1. Windows 에서 `import krx_news_client` 가 실패한다 — `tzdata` 의존성 누락 (CONFIRMED)

- 위치:
  - `src/krx_news_client/models/schemas.py:9` 가 import 시점에 `KST = ZoneInfo("Asia/Seoul")` 를 만든다.
  - `pyproject.toml:27-32` 의 `dependencies` 에 `tzdata` 가 없다.
- 원인: Windows 에는 IANA 시간대 DB 가 없어 `zoneinfo` 가 `tzdata` 패키지를 찾는다. 핵심 의존성(httpx·beautifulsoup4·lxml·pydantic) 중 어느 것도 `tzdata` 를 끌어오지 않는다. `uv.lock` 에서 `tzdata` 를 가져오는 것은 선택 설치인 pandas 와 그 의존성뿐이다(`uv.lock:753`, `:1016`).
- 시나리오: Windows 에서 `pip install krx-news-client` 를 하고 pandas 는 깔지 않는다. 이 상태에서는 아래가 모두 `ZoneInfoNotFoundError` 로 끝난다.
  - `uvx krx-news-client`
  - `import krx_news_client`
  - MCP 서버 기동

  CLI 가 Windows 를 겨냥해 cp949 대응·PowerShell 안내를 하는데 정작 import 가 안 된다.
- 수정:

```diff
 dependencies = [
     "httpx>=0.27.0",
     "beautifulsoup4>=4.12.0",
     "lxml>=5.0.0",
     "pydantic>=2.0.0",
+    # Windows 에는 IANA 시간대 DB 가 없어 ZoneInfo("Asia/Seoul") 가 tzdata 를 찾는다.
+    "tzdata; sys_platform == 'win32'",
 ]
```

- 재발 방지:
  - CI 에 Windows 에서 설치 후 `import` 만 하는 스모크 잡을 둔다.
  - 의존성 선언을 검사하는 테스트를 둔다.

### [High] H1. CLI `dart`·MCP `recent_disclosures`·`get_disclosures()` 가 DART 오류를 빈 목록으로 돌려준다 (CONFIRMED)

- 위치:
  - `src/krx_news_client/queries.py:114-116`(회사별)과 `:121`(전 종목)이 폴링용 관용 경로 `scrape_disclosures` 를 부른다.
  - 관용 경로는 한도 초과(`DartQuotaExceededError`)가 아닌 모든 예외를 로그로 남기고 `break` 한다(`src/krx_news_client/scrapers/dart.py:420-426`).
- 시나리오: 키가 틀렸거나(`010`), 만료됐거나, DART 점검 중(`800`)이다.
  1. 그 상태에서 `krx-news dart` 를 돌린다.
  2. 화면에 "조건에 맞는 공시가 없습니다." 가 찍히고 종료 코드는 0 이다. `--json` 은 `[]`, `--csv` 는 "0건을 저장했습니다" 를 낸다.
  3. MCP 도구는 LLM 에 `[]` 를 넘기고, 모델은 사용자에게 "공시가 없다" 고 답한다.
  4. 회사별 경로에서도 3개 중 2번째 회사가 5xx 를 받으면 그 회사만 조용히 빠진다.
- 죽은 처리: CLI 의 `except DartAPIError`(`cli.py:406`)와 MCP 의 `expected_errors`(`mcp_server.py:87`)는 이 오류를 기다리지만, 이 경로에서는 오류가 거기까지 오지 않는다.
- 원칙: 한 번 부르고 끝나는 조회(CLI·MCP·`get_disclosures`)는 폴링이 아니다. CLAUDE.md 의 "엄격/관용을 섞지 않는다" 와 "조용한 0건보다 예외" 를 따르려면 엄격해야 한다. 폴링(`watch`)만 관용으로 남긴다.
- 수정:

```diff
 # src/krx_news_client/scrapers/dart.py  scrape_disclosures
         corp_code: str | None = None,
+        strict: bool = False,
     ) -> list[Disclosure]:
 ...
             except DartQuotaExceededError:
                 raise
             except Exception:  # noqa: BLE001 - lenient by design, see docstring
+                if strict:
+                    raise
                 logger.exception(...)
                 break

 # src/krx_news_client/queries.py  recent_disclosures
     limit: int | None = 50,
+    strict: bool = True,
 ...
-            for d in await dart.scrape_disclosures(
-                bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls, corp_code=company.corp_code
-            ):
+            for d in await dart.scrape_disclosures(
+                bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls, corp_code=company.corp_code,
+                strict=strict,
+            ):
 ...
-        items = await dart.scrape_disclosures(bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls)
+        items = await dart.scrape_disclosures(
+            bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls, strict=strict
+        )

 # src/krx_news_client/cli.py:239  watch_once -- 폴링은 관용 유지
-        disclosures = await recent_disclosures(dart, tickers=sorted(codes), days=0, limit=None)
+        disclosures = await recent_disclosures(
+            dart, tickers=sorted(codes), days=0, limit=None, strict=False
+        )
```

### [High] H2. `krx-news news` 가 피드 실패를 "기사 없음" 으로 보여 주고 0 으로 끝난다 (CONFIRMED)

- 위치:
  - `src/krx_news_client/cli.py:159` 가 `scrape_news` 를 기본값 `strict=False` 로 부른다(`scrapers/yonhap.py:94`, `:111-115`).
  - 오류 처리는 `cli.py:403-409` 에 있다.
- 시나리오: 연합뉴스가 503 을 주거나 RSS 대신 HTML 을 준다.
  1. 스크레이퍼가 로그만 남기고 `[]` 를 돌려준다.
  2. CLI 는 "조건에 맞는 기사가 지금 피드에 없습니다" 를 찍고 종료 코드 0 으로 끝난다.
  3. `--csv` 는 0건 파일을 쓰므로, 그 파일을 쌓는 크론 작업은 장애를 모른다.
- 함께 고칠 것:
  - `easy.get_news` 는 이미 `strict=True` 를 쓴다(`easy.py:64`). CLI 만 다르다.
  - 엄격으로 바꾸면 두 오류가 실제로 올라온다. `cli.py` 의 except 순서가 이를 잘못 다룬다.
    - `YonhapFeedError` 는 `ValueError` 하위라 `except ValueError`(`:403`)에 먼저 걸린다. 그래서 "잘못된 인자" 와 같은 종료 코드 2 를 받는다. `:406` 이 이 예외를 기다리지만 그 분기는 탈 수 없다.
    - 재시도 뒤에도 실패한 `httpx.HTTPError` 는 잡지 않으므로 트레이스백이 그대로 나간다. 메시지는 `_request` 가 이미 키를 가려 두었다(`base.py:136`, `:147`).
- 수정:

```diff
 # src/krx_news_client/cli.py  _cmd_news
-        articles = await yna.scrape_news(args.feed or ["market"])
+        articles = await yna.scrape_news(args.feed or ["market"], strict=True)

 # src/krx_news_client/cli.py  main -- 외부 서비스 오류(1)를 인자 오류(2)보다 먼저
     except KeyboardInterrupt:
         return 130
+    except (DartAPIError, DartQuotaExceededError, NaverAPIError, YonhapFeedError,
+            httpx.HTTPError) as e:
+        print(f"krx-news: {e}", file=sys.stderr)
+        return 1
     except ValueError as e:
         print(f"krx-news: {e}", file=sys.stderr)
         return 2
-    except (DartAPIError, DartQuotaExceededError, NaverAPIError, YonhapFeedError) as e:
-        print(f"krx-news: {e}", file=sys.stderr)
-        return 1
```

### [Medium] M1. 엄격 백필 `search_disclosures_range` 가 시작일 > 종료일이면 `[]` 를 돌려준다 (CONFIRMED)

- 위치: `src/krx_news_client/scrapers/dart.py:83`(`quarter_ranges` 의 `while cursor <= finish` 가 한 번도 돌지 않는다).
- 시나리오: `search_disclosures_range(bgn_de="20261231", end_de="20260101")` 은 요청 없이 `[]` 를 돌려준다. 백필 스크립트는 그 기간을 "공시 없음" 으로 적재한다.
- 수정:

```diff
     finish = datetime.strptime(end, "%Y%m%d").date()
+    if cursor > finish:
+        raise ValueError(f"start {start} is after end {end}")
```

### [Medium] M2. DART 가 JSON·zip 이 아닌 응답을 주면 오류 종류가 틀린다 (CONFIRMED)

- 위치:
  - `src/krx_news_client/scrapers/dart.py:234`(`resp.json()`)
  - `:107`(`archive.namelist()[0]`)
  - `:357`(`ZipFile`)
- 시나리오:
  - DART 점검 페이지(HTML)를 받으면 `JSONDecodeError` 가 난다. 이것은 `ValueError` 라 CLI 는 "잘못된 인자" 처럼 종료 코드 2 를 내고, MCP 는 모델에게 "인자를 고치라" 는 신호를 준다.
  - 잘린 zip 은 `BadZipFile`, 빈 zip 은 `IndexError` 가 되어 트레이스백이 나간다.
- 수정:

```diff
-            data: dict[str, Any] = resp.json()
+            try:
+                data: dict[str, Any] = resp.json()
+            except ValueError as e:
+                raise DartAPIError(
+                    f"DART returned non-JSON ({resp.headers.get('content-type')})"
+                ) from e
```

  zip 쪽도 `zipfile.BadZipFile` 와 빈 `namelist()` 를 `DartAPIError` 로 바꾼다.

### [Medium] M3. `doctor` 가 첫 번째 키만 검사한다 — 예비 키 오타를 놓친다 (CONFIRMED)

- 위치:
  - `src/krx_news_client/doctor.py:92-93` 은 요청 1회로 키 #1 만 쓴다.
  - 키는 요청마다 번갈아 쓰인다(`dart.py:189-192`).
  - 020 이 아닌 상태는 즉시 올린다(`dart.py:243-244`).
- 시나리오: `DART_API_KEY_2` 에 오타가 있다.
  1. doctor 는 "✓ 동작합니다 (키 2개)" 를 찍는다.
  2. 실사용에서는 두 번에 한 번 `010` 이 난다.
  3. 오류 메시지에 몇 번째 키인지 나오지 않는다.
- 수정: doctor 에서 키마다 `DartScraper(key)` 로 1회씩 확인하고, 오류에 키 번호(값이 아니라)를 붙인다.

### [Low] L1. 소문자 영숫자 종목코드가 검증을 통과한 뒤 아무것도 맞추지 못한다 (CONFIRMED)

- 위치: `src/krx_news_client/companies.py:52-53`. `check_ticker("0193k0")` 가 대문자로 바꾸지 않는다.
- 시나리오: `krx-news news -t 0193k0` 는 연합뉴스의 `[0193K0]` 와 절대 맞지 않아 "기사 없음" 이 나온다.
- 수정: `return normalize_stock_code(text).upper()`.

### [Low] L2. 시각이 없는 항목이 "지금" 시각으로 바뀐다 — 백테스트 입력 오염 (CONFIRMED)

- 위치:
  - `src/krx_news_client/scrapers/toss.py:232` 는 `createdAt` 이 없는 대시보드 항목을 버리지 않는다. 그러면 `base.py:187` 이 `now()` 로 채운다.
  - `src/krx_news_client/scrapers/dart.py:444-445` 는 `rcept_dt` 파싱에 실패하면 `now()` 로 채운다.
- 수정:
  - 토스 `_parse_item` 은 날짜가 없으면 `None` 을 돌려준다. `_parse_company_item` 과 같게 맞추는 것이다.
  - DART 는 `rcept_no[:8]`(접수일)로 대신한다.

### [Low] L3. `watch` 첫 화면이 오늘 공시를 가리고, 이미 본 것으로 표시해 버린다 (CONFIRMED)

- 위치: `src/krx_news_client/cli.py:241`, `:272-273`.
- 원인과 결과:
  1. 공시 시각은 00:00 KST 라 오늘 기사보다 앞에 정렬된다.
  2. `items[-limit:]` 로 자르면 기사만 남는다.
  3. 잘린 공시는 이미 `filter_new` 를 거쳐 본 것으로 표시돼 있어, 다음 바퀴에도 다시 나오지 않는다.
- 덧붙여 `--limit 0` 이면 `items[-0:]` 이 전체 목록이 된다.
- 수정:
  - 첫 바퀴에는 기사와 공시를 따로 `limit` 만큼 자른 뒤 합쳐 정렬한다.
  - `limit <= 0` 이면 빈 목록으로 한다.

### [Low] L4. CLI 가 `DART_API_KEY` 만 보고 키 유무를 판단한다 (CONFIRMED)

- 위치: `src/krx_news_client/cli.py:148`, `:255`. `from_env` 는 `DART_API_KEY_2`·`_3` 도 받는다(`dart.py:34`).
- 시나리오: `_2` 만 설정했다. 그러면 `krx-news dart` 는 되는데, `news -t 삼성전자` 는 키가 없다고 하고 `watch` 는 공시를 폴링하지 않는다.
- 수정: `any(os.environ.get(n) for n in DEFAULT_KEY_ENV)`.

### [Low] L5. 토스 대시보드 파서가 형식 변경을 `strict=True` 에서도 `[]` 로 삼킨다 (CONFIRMED, 차단 중이라 지금은 영향 없음)

- 위치: `src/krx_news_client/scrapers/toss.py:211`.
- 동작:
  - `result.news` 가 없으면 `[]` 가 된다. 회사별 뉴스(`company_news_page`)는 같은 경우 `TossResponseError` 를 낸다.
  - `result: null` 이면 `AttributeError` 가 난다.
- 수정: `result`·`news` 의 타입을 확인하고 아니면 `TossResponseError`.

## 2. 성능 병목

### [Medium] P1. `recent_disclosures` 가 `limit` 과 무관하게 모든 페이지를 받는다 (CONFIRMED 비용 / PLAUSIBLE 수정)

- 위치: `src/krx_news_client/queries.py:114-121` → `scrapers/dart.py:412-431`(마지막 페이지까지) → `queries.py:131` 에서야 자른다.
- 비용:
  - `krx-news dart`(전 종목 1일, 30건)는 `list.json` 을 10~30회 순차 호출한다. 3~10초가 걸린다.
  - MCP `days=7` 은 35~100회 호출로 최대 약 30초가 걸린다.
  - 모두 키 일 한도(2만 건)에서 빠진다.
- 수정: 관용·엄격 구분은 그대로 두고 `scrape_disclosures` 에 멈춤 조건(`enough`)을 준다. `limit` 건이 필터를 통과하면 페이지 넘기기를 멈춘다.
- 전제: DART `list.json` 이 최신순(`sort=date`, `sort_mth=desc` 기본)이어야 한다. 실제 요청으로 확인한 뒤 바꾼다.

### [Medium] P2. `corpCode.xml`(약 30MB XML)을 통째로 읽고 이벤트 루프를 막는다 (CONFIRMED 차단 / PLAUSIBLE 크기)

- 위치: `src/krx_news_client/scrapers/dart.py:103-123` 를 async `fetch_companies` 안(`:313`)에서 동기로 부른다.
- 비용: 압축을 푼 30MB 와 전체 lxml 트리를 합쳐 피크 메모리가 100~200MB 로 추정된다. 파싱하는 0.5~1.5초 동안 MCP 서버의 다른 요청이 멈춘다.
- 수정:
  - `etree.iterparse(tag="list")` 로 스트리밍 파싱하고, 처리한 요소는 `el.clear()` 로 비운다.
  - 호출은 `await asyncio.to_thread(parse_corp_code_xml, content)` 로 한다.

### [Medium] P3. 공시 원문 변환이 이벤트 루프를 막고, 압축 해제 크기에 상한이 없다 (CONFIRMED 차단 / PLAUSIBLE 크기)

- 위치: `src/krx_news_client/scrapers/dart.py:352`(`_unzip_document` 를 동기로 호출), `:361`(파일마다 `archive.read`), `:90-100`(BeautifulSoup).
- 비용: 사업보고서 묶음은 마크업이 수 MB~10MB 를 넘는다. 이것을 전부 파싱한 뒤 `disclosure_text` 가 8,000자로 자른다(`queries.py:147-149`). MCP 서버는 그동안 멈춘다.
- 수정:
  - `await asyncio.to_thread(self._unzip_document, rcept_no, content)`
  - `info.file_size` 합계에 상한(예: 50MB)을 두고, 넘으면 `DartAPIError`.

### [Medium] P4. `watch` 가 폴링마다 오늘 전체 공시 페이지를 처음부터 다시 받는다 (CONFIRMED 비용)

- 위치: `src/krx_news_client/cli.py:239`(`days=0, limit=None`).
- 비용: 종목 없이 돌리면 장 마감 무렵 폴링 1회가 10~15 호출이다. 하루 전체로는 호출 수가 제곱으로 는다.
- 수정: P1 의 멈춤 조건을 "한 페이지가 모두 이미 본 접수번호" 로 써서, 폴링 1회를 약 1호출로 만든다.

### [Low] P5. 회사별 검색이 회사를 하나씩 순서대로 기다린다 (PLAUSIBLE)

- 위치: `src/krx_news_client/queries.py:113-117`.
- 수정: `asyncio.Semaphore(3)` 과 `TaskGroup` 을 쓴다. `DartQuotaExceededError` 가 나면 형제 작업이 취소된다.

### [Low] P6. 회사 목록 첫 로드가 동시에 두 번 일어날 수 있다 (PLAUSIBLE)

- 위치: `src/krx_news_client/companies.py:114-121`.
- 수정: 이벤트 루프별로 진행 중인 작업을 공유한다. 모듈 전역 `asyncio.Lock` 은 `easy._run` 의 루프가 매번 달라 쓸 수 없다.

### [Low] P7. MCP 서버가 도구 호출마다 새 `httpx.AsyncClient` 를 연다 (PLAUSIBLE)

- 위치: `src/krx_news_client/mcp_server.py:117`, `:139`.
- 비용: 호출마다 TLS 핸드셰이크에 50~150ms 가 든다.
- 수정: `build_server` 안에서 `DartScraper` 하나를 지연 생성해 재사용한다.

### [Low] P8. 작은 낭비 (CONFIRMED)

- `CompanyDirectory._suggest` 가 실패할 때마다 이름 색인을 다시 만든다(`src/krx_news_client/companies.py:105`).
- 네이버 `sort="sim"` 과 `since` 를 함께 주면 조기 종료가 없어 최대 10회 호출한다(`src/krx_news_client/scrapers/naver.py:203-209`).

## 3. 운영 및 보안

| 항목 | 상태 | 근거 |
|---|---|---|
| 하드코딩된 시크릿 | 없음 | 키는 환경 변수로만 읽는다(`dart.py:34`, `naver.py:41-42`) |
| 로그·예외의 키 노출 | 가림 | `scrub_exception` 이 HTTP 오류와 원인 체인을 가리고(`base.py:136`, `:147`), httpx 로거에 마스킹 필터를 단다(`redact.py:72-107`). 네이버 키는 헤더로 보내고 `__repr__` 에서 숨긴다. doctor 는 키 값을 찍지 않는다 |
| XML 안전성 | 양호 | lxml 파서가 `resolve_entities=False`·`no_network=True` 다(`dart.py:109`). DTD 를 읽지 않는다 |
| timeout / 재시도 / 백오프 | 양호 | 모든 HTTP 가 `BaseScraper._request` 를 거친다. 15초 timeout, 3회 시도, 429 와 5xx 만 재시도, 429 는 `min(60, 2**n*5)` 초 대기, 그 밖은 `2**n` 초 대기(`base.py:56-67`, `:124-156`). 토스 차단(400)은 재시도하지 않는다 |
| `print` vs logger | 양호 | 라이브러리 코드에 `print` 가 없다. `print` 는 CLI(`cli.py`)와 doctor(`doctor.py`)가 넘겨받은 `out` 에 쓰는 제품 출력뿐이다 |

### [Medium] S1. `--csv` 에 수식 주입(CSV injection) 방지가 없다 (CONFIRMED)

- 위치: `src/krx_news_client/cli.py:125-134`. 엑셀용 BOM 을 일부러 붙이는 출력이다.
- 시나리오:
  - 기사 제목이나 요약이 `=`·`+`·`-`·`@` 로 시작하면 엑셀이 수식으로 실행한다. 제목은 제3자 콘텐츠다.
  - "-3% 급락" 같은 제목은 `#NAME?` 으로 보인다.
- 수정: 문자열 셀이 `= + - @ \t \r` 로 시작하면 앞에 `'` 를 붙인다(OWASP 권고).

### [Low] S2. `.gitignore` 가 `.env` 만 막고 `.env.*` 는 막지 않는다 (CONFIRMED)

- 위치: `.gitignore:9`. 공개 레포라 `.env.local` 에 넣은 DART 키가 커밋될 수 있다.
- 수정: `.env.*` 와 `!.env.example` 을 추가한다.

### [Low] S3. 워크플로 위생 (CONFIRMED)

- `.github/workflows/ci.yml` 에 최상위 `permissions:` 가 없다. `contents: read` 를 둔다.
- `.github/workflows/publish.yml`:
  - 태그와 `pyproject.toml` 버전이 같은지 확인하지 않는다.
  - 배포 전에 테스트를 돌리지 않는다.
  - `pypa/gh-action-pypi-publish@release/v1` 을 움직이는 ref 로 쓰면서 `id-token: write` 를 준다.

  셋 다 SHA 고정과 검증 단계로 보완한다.

### [Low] S4. FIPS 모드 Python 에서 `hashlib.md5` 가 실패한다 (PLAUSIBLE)

- 위치: `src/krx_news_client/scrapers/base.py:52`.
- 수정: `hashlib.md5(url.encode(), usedforsecurity=False)`. id 값은 그대로다.

## 4. 데드 코드와 의존성

| 항목 | 위치 | 판단 |
|---|---|---|
| 쓰지 않는 모듈 로거 | `src/krx_news_client/scrapers/naver.py:38` | 삭제 |
| 같은 함수의 중복 구현 | `_since_to_datetime`(`toss.py:424-429`, `naver.py:264-269`), `parse_pub_date`(`naver.py:77-86`) = `parse_rss_date`(`yonhap.py:66-76`), `_TAG_RE`(`toss.py:107`, `naver.py:55`) | 한 곳으로 모은다 |
| `queries.stock_code` | `src/krx_news_client/queries.py:37-42` | src 에서는 쓰지 않는다. 다만 `queries` 는 라이브러리 사용자에게 열린 모듈이라 지금은 둔다. `companies.looks_like_code` 기반 한 줄로 줄이는 것은 가능하다 |
| scripts 의 잔재 | `scripts/hero_style.py:50` `SERIES`, `scripts/make_hero.py:3` 의 `--with numpy` | 삭제 |
| 공개 Enum 값 | `NewsCategory.DISCLOSURE`·`ANALYSIS`(`schemas.py:43`, `:47`) | 공개 API 라 유지 |
| 선언하지 않은 import | `src/krx_news_client/mcp_server.py:54` `from mcp_types import ToolAnnotations` | `mcp_types` 는 `mcp` 가 끌어오는 별도 배포판이다. `from mcp.types import ToolAnnotations` 로 바꾼다 |
| 핵심 의존성 | httpx·lxml·pydantic·beautifulsoup4 | 모두 쓴다. bs4 는 `_html_to_text` 한 곳뿐이다(P3 를 `lxml.html` 로 바꾸면 뺄 수 있다) |
| 빠진 의존성 | `tzdata`(Windows) | C1 |
| 예제 | `examples/stock_alert.py:57-61` | `strict=False` 라 오류 분기를 탈 수 없다. `strict=True` 로 바꾼다 |

## 5. 패치 로드맵

| 순서 | 등급 | ID | 위치 | 요지 | PR |
|---|---|---|---|---|---|
| 1 | Critical | C1 | `pyproject.toml:27-32`, `schemas.py:9` | Windows `tzdata` 의존성 + Windows import 스모크 CI | **완료 #44** |
| 2 | High | H1 | `queries.py:114-121`, `dart.py:420-426`, `cli.py:239` | 한 번 부르는 DART 조회는 엄격, `watch` 만 관용 | **완료 #44** |
| 3 | High | H2 | `cli.py:159`, `cli.py:399-409` | `news` 엄격 + 외부 오류 종료 코드 1, httpx 오류 처리 | **완료 #44** |
| 3a | Medium | M4 | `cli.py:239`, `:265-284` | `watch` 가 DART 오류에 루프째 죽는다(6절) | 다음 |
| 3b | Medium | M5 | `easy.py:60`, `:90`, `:122` | 문자열 하나를 `tickers` 로 주면 글자로 쪼개진다(6절) | 다음 |
| 4 | Medium | S1 | `cli.py:125-134` | CSV 수식 주입 방지 | 다음 |
| 5 | Medium | M2 | `dart.py:107`, `:234`, `:357` | 비JSON·깨진 zip → `DartAPIError` | 다음 |
| 6 | Medium | M1 | `dart.py:83` | `quarter_ranges` 역순 기간 → `ValueError` | 다음 |
| 7 | Medium | M3 | `doctor.py:92-93` | 키마다 검사 | 다음 |
| 8 | Medium | P1·P4 | `queries.py:114-131`, `cli.py:239` | 멈춤 조건(DART 정렬 확인 후) | 다음 |
| 9 | Medium | P2·P3 | `dart.py:103-123`, `:352-370` | 스트리밍 파싱·`to_thread`·압축 해제 상한 | 다음 |
| 10 | Low | L1–L5, P5–P8, S2–S4 | 위 각 절 | 경계·위생 | 묶어서 |
| 11 | Low | 데드 코드 | 4절 | 정리 | `refactor/type-hints-and-docstrings` |

## 6. 파일별 리뷰에서 추가로 나온 것

[docs/code_reviews/](docs/code_reviews/README.md) 의 파일별 리뷰(기준 커밋 `ed3ccab`)가 위 목록 밖에서 찾은 것이다. 줄 번호는 `ed3ccab` 기준이다.

### [Medium] M4. `watch` 가 DART 오류 한 번에 뉴스 폴링까지 멈춘다 (CONFIRMED)

- 위치: `src/krx_news_client/cli.py:239`, `:265-284`.
- 원인: `watch` 는 종목을 주면 회사별 경로를 탄다. 이 경로는 하루에 한 번 회사 목록(`corpCode.xml`)을 다시 받는데, 이 요청은 엄격 경로라 예외가 그대로 올라온다. `DartQuotaExceededError` 도 마찬가지다. `watch` 루프에는 이 예외를 잡는 곳이 없다.
- 시나리오: 장중에 DART 가 잠깐 503 을 낸다. 그러면 `krx-news watch -t 005930` 전체가 트레이스백으로 끝나고, 키가 없어도 되는 뉴스 폴링까지 함께 멈춘다.
- 수정: 루프 안에서 DART 부분만 `try` 로 감싼다. 오류는 한 줄로 알리고 다음 DART 주기에 다시 시도한다.

### [Medium] M5. 문자열 하나를 `tickers` 로 주면 글자 단위로 쪼개진다 (CONFIRMED)

- 위치: `src/krx_news_client/easy.py:60`, `:90`, `:122`, `src/krx_news_client/scrapers/naver.py:170`, `:243`.
- 시나리오:
  - `get_news(tickers="005930")` 는 `[]` 를 돌려준다(조용한 0건).
  - `get_disclosures("005930")` 는 `'0'` 에 대한 엉뚱한 오류를 낸다.
  - `search_news(..., tickers="005930")` 는 기사마다 `['0','0','5','9','3']` 을 붙인다.
- 수정: `isinstance(tickers, str)` 이면 `[tickers]` 로 감싼다. `get_news` 의 종목도 `check_ticker` 로 정규화한다(`A101000`·`5930` 처리).

### [Medium] M6. 전 종목 경로가 접수번호 중복을 걷어내지 않는다 (PLAUSIBLE)

- 위치: `src/krx_news_client/queries.py:121`.
- 원인: 회사별 경로는 `rcept_no` 로 중복을 없애는데(`:117`), 전 종목 경로는 그러지 않는다.
- 시나리오: 페이지를 넘기는 사이 새 공시가 접수되면, 다음 페이지로 밀린 공시가 두 번 나온다.
- 수정: 두 경로 모두 `rcept_no` 로 모은다.

### [Low] 그 밖

- `src/krx_news_client/scrapers/naver.py:186-191`, `:210`: `limit` 을 1,099 까지 받지만 `start` 가 1001 이 되면 루프가 끝나, 실제로는 최대 1,000건이다. README·docstring 의 1,099 와 어긋난다.
- `src/krx_news_client/scrapers/dart.py:430`, `:448-449`: DART 가 `corp_name`·`stock_code` 를 JSON `null` 로 주면 `Disclosure` 검증이 `try` 밖에서 실패한다. 관용 경로 전체가 멈춘다.
- `src/krx_news_client/scrapers/dart.py:184-187`: 키 회전 커서가 인스턴스 공용이다. 한 인스턴스를 `asyncio.gather` 로 동시에 쓰면 살아 있는 키가 있어도 한도 초과로 끝날 수 있다. 라이브러리 안에서는 순차 호출뿐이다.
- `src/krx_news_client/queries.py:157`: `disclosure_row` 가 날짜를 KST 로 바꾸지 않고 뽑는다. DB 에서 UTC 로 읽어 온 값이면 하루 앞 날짜가 나온다.
- `src/krx_news_client/models/schemas.py:64`, `:81`: 모델이 시간대 없는(naive) datetime 을 받는다. 9시간 밀림(86cc785)과 같은 종류의 위험이다.
- `src/krx_news_client/dedup.py:66-67`: 한 번에 `max_size` 보다 큰 묶음이 오면, 같은 항목을 폴링 때마다 새것으로 낸다.
- `src/krx_news_client/mcp_server.py:100`, `:131`: `limit`·`max_chars` 에 상한이 없다.
- `src/krx_news_client/doctor.py:133`: `find_spec("mcp")` 는 mcp 2.x 인지까지는 보지 않는다.
