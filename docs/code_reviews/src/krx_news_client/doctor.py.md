# src/krx_news_client/doctor.py

기준 커밋: ed3ccab

## 1. 역할

`krx-news doctor` 의 본체다. 연합뉴스 RSS 접속, DART 키, 네이버 검색 키, 선택 설치(pandas·mcp)를 한 화면에 점검한다(doctor.py:1-8). 키 설정에서 막힌 사람이 처음 부르는 명령이라 세 가지를 약속한다:

1. 키 값은 찍지 않는다(doctor.py:3, doctor.py:157, doctor.py:159).
2. 키가 없으면 그 사람의 OS 에 맞는 설정 명령을 보여 준다 — Windows 는 PowerShell, 그 밖은 셸 `export`(doctor.py:32-43).
3. 실패(종료 코드 1)는 "켜 두었는데 동작하지 않는 것"뿐이다. 키가 없는 것은 선택이라 안내만 하고 0 이다(doctor.py:6-7, doctor.py:156-160).

또 `key_setup_hint` 와 `DART_SIGNUP` 은 CLI 의 "DART 키 없음" 오류 메시지에도 쓰인다(cli.py:29, cli.py:51-56).

### 누가 부르나

- `krx_news_client.cli` 가 최상위에서 `DART_SIGNUP`·`key_setup_hint`·`run_doctor` 를 import 한다(cli.py:29). `krx-news doctor` → `_COMMANDS["doctor"] = lambda args, out: run_doctor(out)`(cli.py:368) → `asyncio.run`(cli.py:400). 반환값이 그대로 프로세스 종료 코드가 된다.
- 테스트가 `run_doctor(out, env=..., platform=...)` 를 직접 부른다(test_doctor.py:36-41).
- 패키지 `__init__` 은 이 모듈을 내보내지 않는다.

### 무엇을 import 하나

최상위:

| 줄 | 대상 | 용도 |
|---|---|---|
| doctor.py:12 | `importlib.util` | 선택 설치 확인(`find_spec`) |
| doctor.py:13 | `os` | 기본 환경 `os.environ` |
| doctor.py:14 | `platform as platform_module` | Python 버전 문자열. 매개변수 이름 `platform` 과 겹치지 않게 별칭 |
| doctor.py:15 | `sys` | 기본 `sys.platform` |
| doctor.py:16 | `unicodedata` | 한글 2칸 폭 계산 |
| doctor.py:17-19 | `Mapping`·`Sequence`·`datetime`·`TextIO` | 타입·오늘 날짜 |
| doctor.py:21 | `KST` | 오늘 날짜(KST) |
| doctor.py:22 | `DartAPIError`·`DartQuotaExceededError`·`DartScraper` | DART 점검 |
| doctor.py:23 | `NaverAPIError`·`NaverNewsScraper` | 네이버 점검 |
| doctor.py:24 | `YonhapScraper` | 연합뉴스 점검 |

지연: `krx_news_client.cli._version`(doctor.py:47). cli.py 가 이 모듈을 최상위에서 import 하므로, 여기서 cli 를 최상위 import 하면 순환이 생긴다. 함수 안 import 로 피한다.

### 모듈 상수

| 이름 | 줄 | 값 |
|---|---|---|
| `DART_SIGNUP` | doctor.py:26 | `"https://opendart.fss.or.kr/ (회원가입 → 인증키 신청, 무료)"` |
| `NAVER_SIGNUP` | doctor.py:27 | `'https://developers.naver.com/apps/#/register ("검색" API 선택, 무료)'` |
| `OK`, `FAIL`, `SKIP` | doctor.py:29 | `"✓"`(U+2713), `"✗"`(U+2717), `"–"`(U+2013 en dash) |

## 2. 공개 인터페이스

### `key_setup_hint(names, *, platform=None) -> str` — doctor.py:32-43

- `names`: 환경변수 이름들(`["DART_API_KEY"]`, `["NAVER_CLIENT_ID", "NAVER_CLIENT_SECRET"]`).
- `platform`: 기본 `sys.platform`. `"win"` 으로 시작하면(`win32`) Windows 분기, 그 밖(`linux`·`darwin`·`cygwin` 등)은 셸 분기.
- Windows 반환(두 줄):
  ```
  PowerShell 지금 창에서만: $env:DART_API_KEY="발급받은값"
  계속 쓰려면(새 창부터 적용): setx DART_API_KEY "발급받은값"
  ```
  이름이 여럿이면 각 줄 안에서 `; ` 로 잇는다(doctor.py:36-37).
- 그 밖 반환(두 줄):
  ```
  export DART_API_KEY=발급받은값
  계속 쓰려면 같은 줄을 ~/.zshrc 나 ~/.bashrc 에 넣으세요.
  ```
- 자리표시자 `발급받은값` 만 쓰고 실제 값은 받지도 않는다. 부작용 없음.

### `run_doctor(out, *, env=None, platform=None) -> int` — doctor.py:140-160 (코루틴)

- `out`: 결과를 쓸 텍스트 스트림.
- `env`: 키를 읽을 매핑. 기본 `os.environ`(doctor.py:144). 테스트가 가짜 환경을 넣는다.
- `platform`: 설정 안내용 OS. 기본 `sys.platform`(doctor.py:145).
- 반환: `FAIL` 이 하나라도 찍혔으면 1, 아니면 0.

### 비공개지만 동작을 좌우하는 것

`_version`(doctor.py:46-49), `_pad`(doctor.py:52-55), `_Report`(doctor.py:58-68), `_check_yonhap`(doctor.py:71-78), `_check_dart`(doctor.py:81-105), `_check_naver`(doctor.py:108-125), `_check_extras`(doctor.py:128-137). 4절에서 각각 다룬다.

## 3. 데이터 흐름

```mermaid
flowchart TD
    A[krx-news doctor<br/>cli.py:368] --> B[run_doctor out env=os.environ platform=sys.platform]
    B --> H[머리줄: 버전·Python·platform<br/>doctor.py:147-151]
    H --> Y[_check_yonhap<br/>GET www.yna.co.kr/rss/market.xml]
    Y --> D{DART 키 있음?<br/>DartScraper.from_env env}
    D -- 없음 --> DS[– DART 키 설정 안 됨 + 발급처 + OS별 명령]
    D -- 있음 --> DC[GET opendart.fss.or.kr/api/list.json<br/>bgn_de=end_de=오늘 KST, page_count=1]
    DC --> DR{결과}
    DR -- 000/013 --> DOK[✓ 동작합니다 키 N개]
    DR -- 020 전부 --> DQ[✗ 한도 소진]
    DR -- 기타 상태 --> DE[✗ DART 가 거절]
    DR -- 예외 --> DX[✗ 닿지 못함]
    DS & DOK & DQ & DE & DX --> N{NAVER_CLIENT_ID·SECRET 둘 다?}
    N -- 아니오 --> NS[– 네이버 설정 안 됨 + 발급처 + OS별 명령]
    N -- 예 --> NC[GET openapi.naver.com/v1/search/news.json<br/>query=증시 display=1]
    NC --> NR{결과}
    NR -- 200 items 리스트 --> NOK[✓ 동작합니다]
    NR -- NaverAPIError --> NE[✗ 거절]
    NR -- 예외 --> NX[✗ 닿지 못함]
    NS & NOK & NE & NX --> X[_check_extras: pandas, mcp find_spec]
    X --> F{report.failed?}
    F -- 예 --> R1[✗ 표시를 먼저 고치세요... → 1]
    F -- 아니오 --> R0[키 값은 이 화면에 찍지 않습니다. → 0]
```

- 점검은 순서대로 하나씩 돈다(doctor.py:152-155). 병렬이 아니다.
- HTTP 호출은 최대 세 번: 연합뉴스 1(yonhap.py:124), DART 1(dart.py:228 — 키 하나당 일 20,000건 한도 중 1건), 네이버 1(naver.py:148-155 — 일 25,000건 중 1건). 재시도는 `BaseScraper._request` 규칙(429·5xx·연결 오류만, 최대 3회, base.py:124-156)을 따른다.
- 읽는 환경변수: `env` 의 `DART_API_KEY`·`DART_API_KEY_2`·`DART_API_KEY_3`(dart.py:33, dart.py:174-176), `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`(doctor.py:109-110, naver.py:117-119). 그 밖은 읽지 않는다.

### 출력 예(키 없음, Linux)

```
krx-news doctor -- krx-news-client 0.6.1, Python 3.12.x, linux
✓ 연합뉴스 RSS    마켓+ 기사 4건 (키 없음)
– DART 키         설정 안 됨 (공시·원문·회사명 검색에 필요)
    발급: https://opendart.fss.or.kr/ (회원가입 → 인증키 신청, 무료)
    export DART_API_KEY=발급받은값
    계속 쓰려면 같은 줄을 ~/.zshrc 나 ~/.bashrc 에 넣으세요.
– 네이버 검색 키  설정 안 됨 (krx-news search·search_news 에 필요)
    ...
✓ pandas          설치됨 (to_dataframe)
– mcp             설치 안 됨 (선택: AI 에이전트용 MCP 서버)
    pip install 'krx-news-client[mcp]'

키 값은 이 화면에 찍지 않습니다.
```

이름 열은 화면 폭 16칸에 맞춰 채운다(한글 2칸, doctor.py:52-55, doctor.py:66). 테스트가 모든 줄의 메시지 시작 칸이 같은지 확인한다(test_doctor.py:115-126).

## 4. 함수·클래스별 상세

### `key_setup_hint(names, *, platform=None)` — doctor.py:32-43

2절 참고. `platform or sys.platform` 이라 빈 문자열을 넘겨도 기본값이 된다(doctor.py:34). Windows 분기는 PowerShell 문법(`$env:`)이라 cmd.exe 에서는 첫 줄이 동작하지 않는다(`setx` 는 둘 다 된다). 7절 D7.

### `_version()` — doctor.py:46-49

`cli._version()` 을 그대로 돌려준다(`importlib.metadata`, 없으면 `"0+unknown"`, cli.py:59-65).

### `_pad(text, width)` — doctor.py:52-55

`unicodedata.east_asian_width` 가 `W`·`F` 인 글자를 2칸, 나머지를 1칸으로 세어 `width` 까지 공백을 채운다. 이미 넘쳤으면 최소 1칸(doctor.py:55). 모호 폭(`A`) 글자는 1칸으로 센다 — 지금 이름들(`연합뉴스 RSS`·`DART 키`·`네이버 검색 키`·`pandas`·`mcp`)에는 해당 글자가 없다.

### `class _Report` — doctor.py:58-68

- `__init__(out)`(doctor.py:59-61): `out` 저장, `failed=False`.
- `line(mark, name, message, hint="")`(doctor.py:63-68): `mark == FAIL` 이면 `failed=True`(doctor.py:64-65). 출력 전에 판정하므로 출력 인코딩이 기호를 `?` 로 바꿔도 종료 코드는 맞다. 한 줄 `"{mark} {이름 채움}{message}"`(doctor.py:66) 후 `hint` 의 각 줄을 4칸 들여 찍는다(doctor.py:67-68). `hint` 가 비면 아무것도 더 찍지 않는다.

### `_check_yonhap(report)` — doctor.py:71-78

- `YonhapScraper().fetch_feed("market")` 를 `async with` 안에서 부른다(doctor.py:73-74). `fetch_feed` 는 엄격하다 — HTTP 오류와 RSS 형식 이상(`YonhapFeedError`)을 그대로 올린다(yonhap.py:120-125).
- 모든 예외(`Exception`)를 잡아 `✗ 연합뉴스 RSS  받지 못했습니다: {e}` + 힌트 "네트워크·방화벽을 확인하세요."(doctor.py:75-77).
- 성공이면 `✓ 연합뉴스 RSS  마켓+ 기사 N건 (키 없음)`(doctor.py:78). 0건이어도 ✓ 다(형식이 맞으면 성공).
- 연결 오류는 2초·4초 대기를 두고 3번까지 시도하고, 매번 타임아웃 15초를 쓸 수 있다(base.py:66-67, base.py:146-154) — 방화벽이 패킷을 버리는 환경에서는 이 한 줄에 약 50초가 걸릴 수 있다(7절 D4).

### `_check_dart(report, env, platform)` — doctor.py:81-105

- `DartScraper.from_env(env=env)`(doctor.py:83): `DART_API_KEY`·`_2`·`_3` 중 공백 아닌 값이 하나라도 있으면 성공. 없으면 `ValueError` → `– DART 키  설정 안 됨 (공시·원문·회사명 검색에 필요)` + 힌트 `발급: {DART_SIGNUP}` 과 `key_setup_hint(["DART_API_KEY"], platform=platform)`(doctor.py:84-89). 실패로 세지 않는다.
- 오늘(KST) `YYYYMMDD`(doctor.py:90)로 `search_disclosures(bgn_de=today, end_de=today, page_count=1)`(doctor.py:93) — **엄격 경로**(dart.py:192-242)라 오류 상태가 예외로 온다. `013`(오늘 공시 없음, 주말·새벽)은 정상 dict 라 ✓ 다(test_doctor.py:45).
- 예외 분기(순서 중요, `DartQuotaExceededError`·`DartAPIError` 모두 `Exception` 직계라 순서대로 매칭):
  - `DartQuotaExceededError` → `✗ DART 키  오늘 호출 한도(키당 2만 건)를 다 썼습니다: {e}` + "내일 다시 쓰거나 DART_API_KEY_2 에 두 번째 키를 넣으세요."(doctor.py:94-97).
  - `DartAPIError` → `✗ DART 키  DART 가 거절했습니다: {e}` + `키를 다시 확인하세요: {DART_SIGNUP}`(doctor.py:98-101). 예: `DART API error: 010 등록되지 않은 키입니다.`(test_doctor.py:61-67).
  - 그 밖 `Exception` → `✗ DART 키  DART 에 닿지 못했습니다: {e}`(doctor.py:102-104). 힌트 없음.
- 성공 → `✓ DART 키  동작합니다 (키 {len(dart.api_keys)}개)`(doctor.py:105). 요청은 첫 키로만 간다(020 이면 다음 키로 넘어감, dart.py:214-239). 7절 D1.
- `async with dart` 로 닫는다(doctor.py:92).

### `_check_naver(report, env, platform)` — doctor.py:108-125

- 두 변수 모두 공백 아닌 값인지 직접 본다(doctor.py:109-110). 하나라도 없으면 `– 네이버 검색 키  설정 안 됨 (krx-news search·search_news 에 필요)` + `발급: {NAVER_SIGNUP}` + 두 이름 모두에 대한 설정 명령(doctor.py:111-115). 하나만 설정된 경우도 같은 안내다(7절 D6).
- `NaverNewsScraper.from_env(env=env)` 로 열고 `search_news_page("증시", display=1)`(doctor.py:117-118).
- `NaverAPIError` → `✗ 네이버 검색 키  네이버가 거절했습니다: {e}`(doctor.py:119-121). 401/403 이면 메시지 끝에 영문 발급 안내(`KEY_HELP`)가 붙는다(naver.py:64). 응답이 dict·`items` 리스트가 아니어도 `NaverAPIError`(naver.py:159-160).
- 그 밖 `Exception` → `✗ 네이버 검색 키  네이버에 닿지 못했습니다: {e}`(doctor.py:122-124).
- 성공 → `✓ 네이버 검색 키  동작합니다`(doctor.py:125). 네이버 키는 헤더로만 가고(naver.py:151-154) 메시지에 담기지 않는다.

### `_check_extras(report)` — doctor.py:128-137

`(모듈, extra, 용도)` 두 쌍 — `("pandas", "pandas", "to_dataframe")`, `("mcp", "mcp", "AI 에이전트용 MCP 서버")` — 에 대해 `importlib.util.find_spec(module)` 이 있으면 `✓ {module}  설치됨 ({용도})`, 없으면 `– {module}  설치 안 됨 (선택: {용도})` + `pip install 'krx-news-client[{extra}]'`. 실패로 세지 않는다. 모듈을 실제로 import 하지 않으므로 빠르지만, 버전은 보지 않는다(7절 D2).

### `run_doctor(out, *, env=None, platform=None)` — doctor.py:140-160

- 머리줄(doctor.py:147-151): `krx-news doctor -- krx-news-client {버전}, Python {platform_module.python_version()}, {platform}`.
- 네 점검을 차례로(doctor.py:152-155).
- 실패가 있으면 빈 줄 + `✗ 표시를 먼저 고치세요. 키 값은 이 화면에 찍지 않습니다.` → 1(doctor.py:156-158). 없으면 빈 줄 + `키 값은 이 화면에 찍지 않습니다.` → 0(doctor.py:159-160).
- 부작용: `out` 쓰기, 최대 세 번의 HTTP 요청, `DartScraper` 생성 시 로그 마스킹 필터 등록(dart.py:156). 파일은 쓰지 않는다.
- 이 함수 자체는 예외를 올리지 않도록 짜였다 — 각 점검이 `Exception` 을 잡는다. 다만 `from_env` 가 아닌 곳에서 나는 예외(예: `_version` 의 메타데이터 손상)는 잡지 않는다. `KeyboardInterrupt`·`CancelledError` 는 `Exception` 이 아니라 통과해 CLI 가 130 으로 바꾼다(cli.py:401-402).

## 5. 오류·예외 모델

| 상황 | 표시 | 종료 코드에 미치는 영향 |
|---|---|---|
| 연합뉴스 연결 실패·HTTP 오류·RSS 형식 이상 | `✗ 연합뉴스 RSS  받지 못했습니다: <예외 문자열>` + "네트워크·방화벽을 확인하세요." | 1 |
| DART 키 없음 | `– DART 키  설정 안 됨 ...` + 발급처 + OS별 명령 | 없음 |
| DART 키 전부 한도 소진(020) | `✗ DART 키  오늘 호출 한도(키당 2만 건)를 다 썼습니다: all N configured DART key(s) exhausted daily quota: 020 ...` | 1 |
| DART 오류 상태(010 등) | `✗ DART 키  DART 가 거절했습니다: DART API error: 010 ...` + 발급처 | 1 |
| DART 연결 실패 등 | `✗ DART 키  DART 에 닿지 못했습니다: <예외 문자열>` | 1 |
| 네이버 키 하나 또는 둘 다 없음 | `– 네이버 검색 키  설정 안 됨 ...` + 발급처 + OS별 명령 | 없음 |
| 네이버 401/403 등 | `✗ 네이버 검색 키  네이버가 거절했습니다: Naver search API 401 024: Authentication failed -- Register an app ...` | 1 |
| 네이버 연결 실패 등 | `✗ 네이버 검색 키  네이버에 닿지 못했습니다: <예외 문자열>` | 1 |
| pandas·mcp 없음 | `– pandas  설치 안 됨 (선택: ...)` + pip 명령 | 없음 |

키 노출 점검: 출력에 들어가는 것은 상수 문구, 키 개수, 예외 문자열뿐이다. DART 예외 문자열은 상태 코드와 DART 메시지만 담고(dart.py:237-242), httpx 예외의 `crtfc_key` 는 `scrub_exception` 이 가린다(base.py:136, base.py:147, redact.py:56-69). 네이버 예외는 상태·코드·서버 메시지와 고정 안내뿐이다(naver.py:61-65). 테스트가 세 키 값이 출력에 없는지 확인한다(test_doctor.py:50-51). 약속 1 은 지켜진다.

## 6. 인코딩

- `doctor` 출력에는 cp949 에 없는 기호 ✓·✗·– 가 들어간다(test_doctor.py:130-131 주석). CLI 는 `out` 을 지정하지 않으면 stdout 을 `errors="replace"` 로 바꿔(cli.py:386-388) Windows 에서 `krx-news doctor > out.txt` 가 멈추지 않는다(test_doctor.py:129-143). 대신 그 파일에서는 세 기호가 모두 `?` 로 바뀐다(7절 D3).
- Windows 콘솔에 직접 찍을 때는 Python 이 유니코드 콘솔 API 를 써서 기호가 그대로 보인다.

## 7. 리뷰 소견

### D1. Low — 여러 DART 키 중 첫 키만 확인하고 "키 N개 동작"이라 말한다

- 위치: doctor.py:93, doctor.py:105
- 문제: `search_disclosures` 는 요청마다 다음 키를 쓰고 020 일 때만 같은 호출 안에서 다음 키로 넘어간다(dart.py:214-239). 첫 키가 000/013 을 받으면 바로 끝나므로 `DART_API_KEY_2`·`_3` 은 요청조차 가지 않는다. 그런데 메시지는 `동작합니다 (키 3개)` 다.
- 실패 시나리오: `DART_API_KEY` 는 맞고 `DART_API_KEY_2` 는 오타 → doctor ✓ "키 2개" → 대량 백필 중 첫 키가 020 을 받는 순간 두 번째 키가 010 → `DartAPIError` 로 백필이 멈춘다. doctor 가 막으려던 상황이다. 또 한도 소진 힌트는 이미 `_2` 를 넣은 사람에게도 "DART_API_KEY_2 에 두 번째 키를 넣으세요"라고 한다(doctor.py:96).
- 수정 제안: 키마다 따로 한 번씩 부른다(키당 1건).

  ```python
  # before (doctor.py:91-105)
  async with dart:
      await dart.search_disclosures(bgn_de=today, end_de=today, page_count=1)
  ...
  report.line(OK, "DART 키", f"동작합니다 (키 {len(dart.api_keys)}개)")
  # after
  for i, key in enumerate(dart.api_keys, 1):
      label = "DART 키" if len(dart.api_keys) == 1 else f"DART 키 {i}"
      try:
          async with DartScraper(key) as one:
              await one.search_disclosures(bgn_de=today, end_de=today, page_count=1)
      except DartQuotaExceededError as e: ...
      except DartAPIError as e: ...
      else:
          report.line(OK, label, "동작합니다")
  ```
- 확신도: CONFIRMED.

### D2. Low — `mcp` 설치 여부만 보고 버전(2.x)을 확인하지 않는다

- 위치: doctor.py:133
- 문제: `find_spec("mcp")` 는 어떤 버전이든 패키지가 있으면 참이다. 서버는 `mcp>=2.0,<3`(pyproject.toml:49)의 `mcp.server.mcpserver`·`mcp_types` 를 import 한다(mcp_server.py:52-54). 다른 도구 때문에 1.x 가 깔린 환경에서 doctor 는 "✓ mcp 설치됨" 인데 `krx-news mcp` 는 "needs the mcp extra" 로 실패한다.
- 수정 제안:

  ```python
  # after (mcp 항목만)
  ok = importlib.util.find_spec("mcp") is not None and \
       importlib.util.find_spec("mcp.server.mcpserver") is not None
  ```
  또는 `importlib.metadata.version("mcp")` 의 주 버전을 비교한다. pandas 도 `>=2.0` 을 요구하므로(pyproject.toml:52) 같은 방식이 맞다.
- 확신도: CONFIRMED(버전 미확인). 1.x 에 해당 모듈이 없다는 전제는 PLAUSIBLE.

### D3. Low — cp949 로 리디렉션하면 ✓·✗·– 가 모두 `?` 가 되어 성공·실패를 기호로 구분할 수 없다

- 위치: doctor.py:29, doctor.py:66
- 문제: 6절. 종료 코드는 맞지만(`failed` 는 출력 전에 판정), 사용자가 이슈에 붙여 넣는 `doctor > out.txt` 결과에서 줄마다 `?` 만 보인다. 끝 문구도 `? 표시를 먼저 고치세요` 가 되어 의미를 잃는다.
- 실패 시나리오: 한국어 Windows 에서 `krx-news doctor > doctor.txt` → 모든 점검 줄이 `? DART 키 ...` 로 시작.
- 수정 제안: 출력 스트림이 기호를 인코딩할 수 있는지 보고 ASCII 대체를 쓴다.

  ```python
  def _marks(out: TextIO) -> tuple[str, str, str]:
      try:
          "✓✗–".encode(getattr(out, "encoding", None) or "utf-8")
          return "✓", "✗", "–"
      except (UnicodeEncodeError, LookupError):
          return "OK", "NG", "--"
  ```
  (`_Report.line` 의 `mark == FAIL` 비교는 논리 값으로 바꾼다.)
- 확신도: PLAUSIBLE(test_doctor.py:130-131 주석이 세 기호가 cp949 에 없다고 적고 있다).

### D4. Low — 네트워크가 막힌 곳에서 doctor 가 수 분 걸릴 수 있다

- 위치: doctor.py:73-74, doctor.py:92-93, doctor.py:117-118, doctor.py:152-154
- 문제: 각 점검이 일반 스크레이퍼 설정(타임아웃 15초, 연결 오류 3회 재시도·2초·4초 대기, base.py:66-67, base.py:146-154)을 그대로 쓰고, 세 점검을 순서대로 기다린다. 방화벽이 응답 없이 패킷을 버리면 한 소스당 약 15×3+6 ≈ 51초, 세 소스 합쳐 약 2분 반 동안 아무 출력도 없을 수 있다. "키 설정에서 막힌 사람"이 처음 부르는 명령으로는 길다.
- 수정 제안: 점검용 스크레이퍼는 `max_retries = 1`, `timeout = 5` 로 낮추고 세 점검을 `asyncio.gather` 로 돌린 뒤 정해진 순서로 찍는다.

  ```python
  yna = YonhapScraper(); yna.max_retries, yna.timeout = 1, 5.0
  ```
- 확신도: PLAUSIBLE(네트워크 상태에 달림).

### D5. Nit — 예외 문자열이 비면 원인이 안 보인다

- 위치: doctor.py:76, doctor.py:103, doctor.py:123
- 문제: `f"...: {e}"` 만 찍는다. httpx 타임아웃류처럼 `str(e)` 가 빈 예외는 `받지 못했습니다: ` 로 끝난다.
- 수정 제안: `f"받지 못했습니다: {type(e).__name__}: {e}"`.
- 확신도: PLAUSIBLE.

### D6. Nit — 네이버 키를 하나만 넣은 경우도 "설정 안 됨(선택)"으로 넘어간다

- 위치: doctor.py:110-115
- 문제: 문서의 기준("켜 두었는데 동작하지 않는 것만 실패", doctor.py:6)으로 보면 ID 만 넣고 SECRET 을 빠뜨린 것은 "켜 두려다 실패"에 가깝다. 지금은 종료 코드 0 이고, 안내는 두 변수 모두의 설정 명령을 보여 줘 어느 쪽이 빠졌는지 말하지 않는다.
- 수정 제안: 빠진 이름만 골라 `key_setup_hint(missing, ...)` 를 보여 주고, 하나라도 설정돼 있으면 `FAIL` 로 찍는다.
- 확신도: CONFIRMED(동작). 정책 판단은 유지보수자 몫.

### D7. Nit — Windows 안내가 PowerShell 만 가정한다

- 위치: doctor.py:35-41
- 문제: cmd.exe 사용자는 첫 줄 `$env:DART_API_KEY="..."` 를 그대로 치면 동작하지 않는다(`set DART_API_KEY=...` 가 맞다). `setx` 줄은 둘 다에서 된다. 안내 문구에 "PowerShell" 이라 적혀 있어 큰 문제는 아니다.
- 수정 제안: 첫 줄 뒤에 `(cmd.exe: set DART_API_KEY=발급받은값)` 를 덧붙인다.
- 확신도: CONFIRMED.

### 점검했고 문제없던 것

- 키 값 비노출: 5절. 테스트로도 확인된다.
- 종료 코드 정책: 키 없음 → `SKIP`(0), 동작 안 함 → `FAIL`(1). 설계와 일치하고 테스트된다(test_doctor.py:54-58, 61-91).
- DART 점검에 엄격 경로(`search_disclosures`)를 써서 잘못된 키가 0건으로 묻히지 않는다(관용 `scrape_disclosures` 를 쓰지 않은 것이 맞다).
- 오늘 날짜를 KST 로 계산한다(doctor.py:90). UTC 로 재면 KST 09:00 이전에 하루 전 날짜가 된다.
- `013`(오늘 공시 없음)을 성공으로 본다 — 주말·새벽 실행에서 거짓 실패가 없다.
- `failed` 를 출력 전에 판정해 인코딩과 무관하게 종료 코드가 맞다.
- `async with` 로 세 스크레이퍼 모두 닫는다.
- `_version` 지연 import 로 cli ↔ doctor 순환 import 를 피한다.
- 열 맞춤이 한글 폭을 고려한다(test_doctor.py:115-126).

## 8. 테스트 커버리지

| 테스트 | 덮는 동작 |
|---|---|
| tests/test_doctor.py::test_all_good | 세 점검 ✓, 키 값 비노출, 종료 코드 0 (doctor.py:78, 105, 125) |
| tests/test_doctor.py::test_no_keys_is_not_a_failure_but_explains | 키 없음 → SKIP + 발급처 + `export` 안내, 0 (doctor.py:84-89, 110-115) |
| tests/test_doctor.py::test_broken_dart_key_fails | DART 010 → ✗, 1 (doctor.py:98-101) |
| tests/test_doctor.py::test_quota_exhausted_is_reported | DART 020 → ✗ 한도, 1 (doctor.py:94-97) |
| tests/test_doctor.py::test_naver_401_fails | 네이버 401 → ✗, 1 (doctor.py:119-121) |
| tests/test_doctor.py::test_yonhap_down_fails | 연합뉴스 503 → ✗, 1 (doctor.py:75-77) |
| tests/test_doctor.py::test_windows_hint_uses_powershell | `key_setup_hint` Windows 분기 (doctor.py:35-41) |
| tests/test_doctor.py::test_unix_hint_uses_export | 셸 분기, 이름 여럿 (doctor.py:42-43) |
| tests/test_doctor.py::test_cli_doctor_subcommand | CLI 연결 (cli.py:368) |
| tests/test_doctor.py::test_columns_line_up_with_korean_names | `_pad` 한글 폭 (doctor.py:52-55) |
| tests/test_doctor.py::test_cli_survives_a_cp949_stdout | cp949 stdout 에서도 끝까지 출력 (cli.py:372-388 과 함께) |

테스트가 없는 분기:

- `_check_dart` 의 일반 `Exception` 분기(doctor.py:102-104)와 `_check_naver` 의 일반 `Exception` 분기(doctor.py:122-124): `httpx.ConnectError` 를 내는 목으로.
- `_check_extras` 의 "설치 안 됨" 분기(doctor.py:135-137): dev 설치에는 pandas·mcp 가 다 있어 늘 ✓ 경로만 돈다. `monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)` 로.
- 네이버 키 하나만 설정(doctor.py:110).
- DART 키 여러 개(D1을 고친다면 키별 결과).
- `run_doctor` 의 기본 인자(`env=None`, `platform=None`)로 `os.environ`·`sys.platform` 을 쓰는지 — `test_cli_doctor_subcommand` 가 간접적으로만 덮는다.
- 머리줄 형식(버전·Python·플랫폼).
