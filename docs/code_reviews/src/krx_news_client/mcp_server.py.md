# src/krx_news_client/mcp_server.py

기준 커밋: ed3ccab

## 1. 역할

AI 에이전트(Claude·Cursor 등)에게 DART 전자공시 검색·원문 읽기를 주는 MCP(Model Context Protocol) 서버다. stdio 전송 하나만 쓴다(mcp_server.py:170). 도구는 DART 전용이다 — 연합뉴스 RSS("AI 학습 및 활용 금지")와 네이버 검색 API(결과의 AI 입력 금지)는 이용 조건 때문에 **일부러** 도구로 내지 않는다(mcp_server.py:7-10, README.md:111). 이 결정은 결함이 아니다.

`mcp` 패키지는 이 모듈 안에서만, 그것도 `build_server` 를 부를 때 import 한다(mcp_server.py:12-13, mcp_server.py:51-58). 그래서 기본 설치(`pip install krx-news-client`)에는 의존성이 늘지 않고, `krx-news-client[mcp]`(pyproject.toml:48-50, `mcp>=2.0,<3`)가 있어야 서버가 뜬다.

### 누가 부르나

- 콘솔 스크립트 `krx-news-client-mcp = "krx_news_client.mcp_server:main"`(pyproject.toml:38). README 의 등록 명령은 `uvx --from 'krx-news-client[mcp]' krx-news-client-mcp`(README.md:102, mcp_server.py:5, mcp_server.py:159-160).
- `krx-news mcp` 하위 명령: cli.py:290-293 이 `main([])` 를 부른다(지연 import, cli.py:291).
- MCP 레지스트리(server.json)는 `uvx --from krx-news-client[mcp]==0.6.1 krx-news-client mcp` 로 실행하게 적혀 있어(server.json:19-25, server.json:37-42) 위 `krx-news mcp` 경로를 탄다. 필요한 환경변수는 `DART_API_KEY`(server.json:29-36).
- `python -m krx_news_client.mcp_server`(mcp_server.py:177-178).
- 테스트는 `build_server` 에 목 팩토리를 넣어 직접 부른다(test_cli_mcp.py:228-233, test_cli_mcp.py:279-286).

### 무엇을 import 하나

최상위:

| 줄 | 대상 |
|---|---|
| mcp_server.py:18-21 | `argparse`·`functools`·`sys`·`Sequence` |
| mcp_server.py:23-29 | `MAX_COMPANY_DAYS`(3660)·`MAX_DAYS`(7)·`disclosure_row`·`disclosure_text`·`recent_disclosures` (queries.py) |
| mcp_server.py:30 | `DartAPIError`·`DartQuotaExceededError`·`DartScraper` (scrapers/dart.py) |

지연(함수 안):

| 줄 | 대상 | 이유 |
|---|---|---|
| mcp_server.py:52 | `mcp.server.mcpserver.MCPServer` | 선택 의존성 |
| mcp_server.py:53 | `mcp.server.mcpserver.exceptions.ToolError` | 선택 의존성 |
| mcp_server.py:54 | `mcp_types.ToolAnnotations` | 선택 의존성 |
| mcp_server.py:60, mcp_server.py:166 | `krx_news_client.cli._version` | 버전 문자열. cli.py 전체(doctor·연합뉴스·네이버 스크레이퍼 포함)를 같이 읽는다 |

### 모듈 상수

- `_INSTRUCTIONS`(mcp_server.py:32-41): 서버 `instructions` 로 클라이언트에 전달되는 한국어 사용 안내. 두 단계 사용법(`recent_disclosures` → `read_disclosure`), 종목을 주면 최대 `MAX_COMPANY_DAYS`일·전 시장은 최대 `MAX_DAYS`일(f-string 으로 상수 반영), 회사명은 DART 정식 이름(현대차 X, 현대자동차 O), 접수일은 KST 날짜이고 시각 없음, 출처 URL 을 보여 주고 투자 권유를 하지 말 것.
- `_MISSING_KEY`(mcp_server.py:43-46): 키 없음 도구 오류 메시지(영문). 발급처 `https://opendart.fss.or.kr/` 와 "MCP 클라이언트 설정의 이 서버 env 에 넣으라"는 안내. 키 값은 없다.
- `__all__ = ["build_server", "main"]`(mcp_server.py:174).

## 2. 공개 인터페이스

### 2.1 `build_server(dart_factory=DartScraper.from_env)` — mcp_server.py:49-151

서버 객체(`MCPServer`)를 만들어 돌려준다. 실행은 하지 않는다.

- `dart_factory`: 인자 없이 `DartScraper` 를 돌려주는 호출 가능 객체. 기본은 `DartScraper.from_env`(환경변수 `DART_API_KEY`·`_2`·`_3`, dart.py:33, dart.py:163-182). 도구 호출마다 새로 불린다(mcp_server.py:117, mcp_server.py:139) — 환경변수를 호출 시점에 읽고, 호출마다 HTTP 클라이언트를 새로 연다.
- 서버 메타데이터(mcp_server.py:62-68): `name="krx-news-client"`, `title="DART 전자공시 (Korean stock filings)"`(server.json:4 와 같음), `instructions=_INSTRUCTIONS`, `website_url=".../krx-news-client#ai-에이전트mcp"`(README.md:95 제목 `## AI 에이전트(MCP)` 의 GitHub 앵커), `version=_version()`.

### 2.2 도구 `recent_disclosures` — mcp_server.py:92-127

- 등록: `@server.tool(name="recent_disclosures", title="최근 DART 공시 찾기", annotations=read_only)`(mcp_server.py:92). 파이썬 함수 이름은 `recent_disclosures_tool` 이지만 노출 이름은 `recent_disclosures` 다(queries 의 같은 이름 함수와 겹치지 않게).
- 주석(annotations, mcp_server.py:69): `readOnlyHint=True`, `openWorldHint=True`(외부 DART 에 닿음), `idempotentHint=True`. `destructiveHint` 는 지정하지 않는다(읽기 전용이면 의미 없음).
- 매개변수(mcp_server.py:94-101). 타입 주석과 기본값에서 SDK 가 입력 스키마를 만들고, 독스트링(mcp_server.py:102-116)이 설명이 된다:

| 이름 | 타입 | 기본 | 뜻·제약 |
|---|---|---|---|
| `ticker` | `str \| None` | `None` | 6자리 KRX 코드(`"005930"`, `A005930` 도 됨) 또는 DART 정식 회사명. **하나만** 받는다. 비우거나 빈 문자열이면 전 시장 |
| `keyword` | `str \| None` | `None` | 제목 부분 일치(대소문자 구분, 한국어). 예: 유상증자·자기주식·공급계약·배당 |
| `days` | `int` | `1` | 0=오늘, 1=어제·오늘. 종목이 있으면 0~3660, 전 시장이면 0~7 (queries.py:94-101). 독스트링은 숫자를 하드코딩한다(mcp_server.py:109-110) |
| `market` | `str \| None` | `None` | `kospi`·`kosdaq`·`konex`·`etc`(대소문자 무시) 또는 DART 코드 `Y`·`K`·`N`·`E`(queries.py:45-51) |
| `include_corrections` | `bool` | `False` | 참이면 `[기재정정]`·`[첨부정정]`·`[첨부추가]`·`[정정]` 공시 포함(schemas.py:12) |
| `limit` | `int` | `30` | 최대 행 수. 1 이상(queries.py:102-103). 상한 없음 |

- 반환: `list[dict]`. 각 dict 는 `disclosure_row`(queries.py:153-164): `rcept_no`(14자리)·`date`(접수일 `YYYY-MM-DD`, KST)·`company`·`ticker`·`title`(공백 접음)·`market`(`corp_cls`)·`is_correction`·`url`(`https://dart.fss.or.kr/dsaf001/main.do?rcept_no=...`). 접수번호 역순(최신 먼저, queries.py:130).
- MCP 결과: SDK 가 반환 타입으로 출력 스키마를 만들고 리스트를 `{"result": [...]}` 형태의 structured content 로 싣는다고 테스트가 가정한다(`rows.get("result", rows)`, test_cli_mcp.py:251, test_cli_mcp.py:261). 텍스트 content 에는 같은 내용의 JSON 이 들어간다(SDK 동작).

### 2.3 도구 `read_disclosure` — mcp_server.py:129-140

- 등록: `@server.tool(title="공시 원문 읽기", annotations=read_only)`(mcp_server.py:129). 이름은 함수 이름 `read_disclosure`. 패키지 최상위의 동기 함수 `krx_news_client.read_disclosure`(easy.py:133)와 이름만 같고 별개다.
- 매개변수(mcp_server.py:131): `rcept_no: str`(필수, 14자리 숫자 — queries.py:139-140), `max_chars: int = 8000`(1 이상 — queries.py:141-142, 상한 없음).
- 반환: `str`. zip 안 파일마다 `## <파일명>` 머리와 태그를 걷어낸 본문을 빈 줄로 이어 붙이고, `max_chars` 를 넘으면 잘라 `[... N자 생략 -- max_chars 를 늘려 더 읽기]` 를 붙인다(queries.py:146-149). 이어 읽기(offset)는 없고, 더 읽으려면 `max_chars` 를 키워 처음부터 다시 받는다(독스트링 "Raise it to read on", mcp_server.py:137).

### 2.4 프롬프트 `disclosure_briefing` — mcp_server.py:142-149

- 등록: `@server.prompt(title="종목 공시 브리핑")`. 이름은 함수 이름.
- 인자: `ticker: str`(필수), `days: str = "7"`(MCP 프롬프트 인자는 문자열이라 `str`).
- 반환: 한국어 사용자 메시지 한 개. `recent_disclosures(ticker={ticker!r}, days={days})` 로 찾고, 정정이 아닌 주요 공시 3건까지 `read_disclosure` 로 원문을 읽어 금액·일정·상대방을 한 건에 세 줄로 정리, 각 URL 을 붙이고 투자 판단은 하지 말라는 지시. `days` 는 검증하지 않고 문자열 그대로 끼운다.

### 2.5 `main(argv=None) -> int` — mcp_server.py:154-171

- 파서: `prog="krx-news-client-mcp"`, 설명 "DART 공시를 AI 에이전트에 주는 MCP 서버 (stdio). DART_API_KEY 가 필요합니다.", 맺음말에 Claude Code 등록 예시(mcp_server.py:155-162).
- 옵션: `--version`(`store_true`, "버전을 찍고 끝낸다", mcp_server.py:163). argparse 의 `action="version"` 이 아니라 직접 처리한다.
- `argv` 가 `None` 이면 `sys.argv[1:]`(mcp_server.py:164). `krx-news mcp` 는 `[]` 를 넘긴다(cli.py:293).
- `--version`: stdout 에 `krx-news-client-mcp <버전>` 후 0(mcp_server.py:165-169).
- 그 밖: `build_server().run("stdio")` — 클라이언트가 stdin 을 닫을 때까지 블록 — 후 0(mcp_server.py:170-171).

## 3. 데이터 흐름

### 3.1 서버 기동

```mermaid
flowchart TD
    A[krx-news-client-mcp 또는 krx-news mcp] --> B[main argv]
    B --> C{--version?}
    C -- yes --> D[print 버전, 0]
    C -- no --> E[build_server]
    E --> F{mcp 패키지 import 성공?<br/>mcp_server.py:51-54}
    F -- no --> G[SystemExit 'needs the mcp extra' → 종료 코드 1]
    F -- yes --> H[MCPServer 생성<br/>도구 2개·프롬프트 1개 등록]
    H --> I[server.run stdio<br/>mcp_server.py:170]
```

키는 기동 때 확인하지 않는다. 키가 없어도 서버는 뜨고, 도구를 부를 때 `ToolError(_MISSING_KEY)` 를 돌려준다(mcp_server.py:71-75) — 클라이언트 목록에서 서버가 "실패"로 보이지 않고 모델이 설정 방법을 읽게 하려는 선택이다.

### 3.2 도구 호출

```mermaid
sequenceDiagram
    participant M as 모델(클라이언트)
    participant S as MCPServer
    participant W as expected_errors wrapper
    participant T as 도구 함수
    participant Q as queries
    participant D as DartScraper
    participant API as opendart.fss.or.kr
    M->>S: tools/call recent_disclosures {ticker, keyword, days, ...}
    S->>W: 인자 검증(스키마) 후 호출
    W->>T: await fn(**kwargs)
    T->>D: open_dart() = dart_factory() (키 없음 → ToolError)
    T->>Q: recent_disclosures(dart, tickers=[ticker] or None, ...)
    Q->>API: (종목 1개) GET /api/corpCode.xml (하루 캐시) → GET /api/list.json?corp_code=...
    Q->>API: (종목 없음) GET /api/list.json 페이지 끝까지
    API-->>Q: JSON
    Q-->>T: list[Disclosure]
    T-->>W: [disclosure_row(d) ...]
    W-->>S: 결과 또는 ToolError(str(e))
    S-->>M: content + structuredContent / isError
```

단계별:

1. 클라이언트 → SDK 가 입력 스키마로 타입을 검증하고 호출한다(SDK 동작).
2. `expected_errors` 래퍼(mcp_server.py:83-88)가 도구 코루틴을 감싼다.
3. `open_dart()`(mcp_server.py:71-75)가 스크레이퍼를 만든다. `from_env` 의 `ValueError` → `ToolError(_MISSING_KEY)`.
4. `recent_disclosures` 도구는 `async with` 로 스크레이퍼를 열고 닫으며 `queries.recent_disclosures` 를 부른다(mcp_server.py:117-126). `ticker` 가 참이면 `[ticker]`, 아니면 `None`(mcp_server.py:120). 종목 하나는 항상 "회사별 검색"(queries.py:94, 1 ≤ 10)이라 회사 목록 `corpCode.xml`(dart.py:305)을 프로세스당 하루 한 번 받고(companies.py:114-121), 회사 `corp_code` 로 `list.json`(dart.py:228)을 페이지 끝까지 부른다. 종목이 없으면 전 시장 `list.json`.
5. `read_disclosure` 도구는 `queries.disclosure_text` → `GET /api/document.xml?rcept_no=...`(dart.py:344-346) → zip 풀기·태그 제거(dart.py:350-365) → 자르기.
6. 반환값을 SDK 가 직렬화한다. 오류는 7절.

### 3.3 읽는 환경변수

| 변수 | 어디서 |
|---|---|
| `DART_API_KEY`·`DART_API_KEY_2`·`DART_API_KEY_3` | 기본 `dart_factory`(`DartScraper.from_env`, dart.py:174-176), 호출마다 |

이 모듈은 `NAVER_*`·`NO_COLOR` 를 읽지 않는다.

### 3.4 표준 입출력

stdio 전송이라 stdout 은 JSON-RPC 전용이다. 이 모듈은 stdout 에 쓰지 않는다(`--version` 경로 제외). 라이브러리의 `logger.exception`(예: dart.py:418-420)은 로깅 설정이 없으면 lastResort 핸들러로 **stderr** 에 가므로 프로토콜을 깨지 않는다. `krx-news mcp` 경로는 `cli.main` 이 먼저 stdout·stderr 를 `errors="replace"` 로 바꾸는데(cli.py:386-388), SDK 의 stdio 전송이 자체 UTF-8 래퍼를 쓰면 영향이 없다(SDK 구현에 달림).

## 4. 함수·클래스별 상세

### `build_server(dart_factory=DartScraper.from_env)` — mcp_server.py:49-151

- mcp_server.py:51-58: `mcp` import 실패 → `SystemExit("krx-news-client-mcp needs the mcp extra: pip install 'krx-news-client[mcp]'")`. `pragma: no cover` 로 테스트에서 빠져 있다. `mcp` 1.x 처럼 패키지는 있지만 `mcp.server.mcpserver` 가 없는 경우에도 같은 메시지가 나온다 — "이미 설치했다"는 사용자에게는 버전 문제임이 드러나지 않는다(7절 M6).
- mcp_server.py:60: `cli._version` 지연 import.
- mcp_server.py:62-68: 서버 생성.
- mcp_server.py:69: 공통 주석 객체 `read_only`.
- 지역 함수 `open_dart()`(mcp_server.py:71-75): 2.1·3.2 참고. `ValueError` 만 바꾼다. 팩토리가 다른 예외를 내면 그대로 올라가 SDK 가 일반 오류로 감싼다.
- 지역 데코레이터 `expected_errors(fn)`(mcp_server.py:77-90): `functools.wraps` 로 이름·독스트링·`__wrapped__` 를 보존해 SDK 가 원래 시그니처로 스키마를 만들게 한다. `ValueError`·`DartAPIError`·`DartQuotaExceededError` 를 `ToolError(str(e))` 로 바꿔(`from e`) 모델이 메시지를 읽고 인자를 고치게 한다. 주석(mcp_server.py:80)대로 SDK 는 `ToolError` 가 아닌 예외의 메시지를 숨긴다. `ToolError` 자체(키 없음)는 이 튜플에 없으므로 그대로 통과한다.
- 도구·프롬프트 등록(mcp_server.py:92-149) 후 `server` 반환(mcp_server.py:151).
- 부작용: 없음(네트워크·파일 없음). 도구 실행 시 DART HTTP 요청과 `install_log_masking`(dart.py:156) 의 로거 필터 등록(멱등).

### `recent_disclosures_tool(...)` — mcp_server.py:94-127

2.2 참고. 분기는 `ticker` 참/거짓 하나(mcp_server.py:120). 빈 문자열 `""` 은 거짓이라 전 시장이 된다. 공백 문자열 `" "` 은 참이라 `check_ticker` 가 `ValueError`(companies.py:54-58) → `ToolError`.

### `read_disclosure(rcept_no, max_chars=8000)` — mcp_server.py:131-140

2.3 참고. URL 통째로 넣으면 `ValueError("rcept_no must be 14 digits, got '...'")` → `ToolError`. 없는 접수번호(013)는 `ValueError("DART has no document ...")`(queries.py:144-145) → `ToolError`. 014 등은 `DartAPIError` → `ToolError`.

### `disclosure_briefing(ticker, days="7")` — mcp_server.py:143-149

2.4 참고. 동기 함수, 부작용 없음.

### `main(argv=None)` — mcp_server.py:154-171

2.5 참고. `KeyboardInterrupt` 를 잡지 않는다.

## 5. 오류·예외 모델

| 상황 | 발생 위치 | 모델이 보는 것 |
|---|---|---|
| 키 없음 | dart.py:177-181 → mcp_server.py:74-75 | `isError` 결과, 메시지 `_MISSING_KEY`(발급처·설정 위치) (test_cli_mcp.py:279-294) |
| 잘못된 `ticker`(`"12"`), 없는 회사명(`"현대차"`) | companies.py:54-58, 94-96 → mcp_server.py:87-88 | `isError`, 후보 이름 포함 메시지 예: `no listed company named '현대차' in DART. Did you mean: 현대자동차 (005380)?` (test_cli_mcp.py:267-276) |
| ETF 코드 등 DART 목록에 없음 | companies.py:89-92 | `isError`, "ETF·ETN and other funds do not file DART disclosures" |
| `days` 범위 밖, `limit < 1`, 모르는 `market` | queries.py:96-104 | `isError`, 허용 범위가 담긴 메시지 |
| `rcept_no` 형식·`max_chars < 1`·없는 원문 | queries.py:139-145 | `isError`, 메시지 |
| DART 오류 상태(원문 014, 회사 목록 010 등) | dart.py:333, dart.py:307 | `isError`, `DART document error: 014 ...` |
| 모든 키 할당량 소진(020) | dart.py:240-242, dart.py:334-336 | `isError`, `all N configured DART key(s) exhausted daily quota: ...` |
| **목록 조회(`list.json`) 중 020 외 DART 오류·네트워크 오류** | dart.py:417-421 에서 삼킴 | **오류 없이 빈 목록 또는 일부 목록**(7절 M1) |
| 네트워크 오류(회사 목록·원문), 손상된 zip(`BadZipFile`) | base.py:133-154, dart.py:352 | SDK 의 일반 오류 — 원인 메시지가 숨겨진다(mcp_server.py:80 주석, 7절 M2) |
| 잘못된 인자 타입(`days: "abc"`) | SDK 입력 검증 | SDK 의 검증 오류 |
| `mcp` 미설치 | mcp_server.py:55-58 | (서버가 뜨지 않음) stderr 메시지, 종료 코드 1 |

키 노출: `_MISSING_KEY` 에는 키가 없고, `DartAPIError`·`DartQuotaExceededError`·`ValueError` 메시지에도 키가 없다(dart.py:178-181, dart.py:237-242). httpx 예외 메시지 속 `crtfc_key` 는 `scrub_exception` 이 가린다(base.py:136, base.py:147). 도구 결과로 키가 모델에 들어갈 경로는 찾지 못했다.

## 6. 동시성

- 도구 호출마다 새 `DartScraper` 와 새 `httpx.AsyncClient` 를 쓰므로 호출 사이에 연결·키 순환 커서(dart.py:161, dart.py:184-187)를 공유하지 않는다. 여러 키가 있으면 `_next_key` 가 요청마다 커서를 하나씩 올리므로(dart.py:184-187, dart.py:216) 한 도구 호출 안에서는 키를 돌아가며 쓰고, 020 을 받으면 다음 키로 재시도한다(dart.py:214-239). 도구 호출마다 커서가 0 에서 다시 시작해 첫 페이지는 늘 첫 키로 간다.
- 회사 목록 캐시는 모듈 전역 dict(companies.py:28)다. 캐시가 빈 상태에서 두 호출이 동시에 오면 둘 다 `corpCode.xml`(약 3.6MB)을 받는다(잠금 없음, companies.py:116-120). 결과는 같고 낭비만 있다(7절 M5).

## 7. 리뷰 소견

### M1. High — 목록 조회가 DART 오류를 삼켜, 에이전트가 "공시 없음"으로 답한다

- 위치: mcp_server.py:118-126 → queries.py:114-116, queries.py:121 → dart.py:410-421
- 문제: `recent_disclosures` 는 관용 경로 `scrape_disclosures` 를 쓴다. 020 이외의 DART 상태(010 등록되지 않은 키, 011 사용할 수 없는 키, 800 시스템 점검 등)와 네트워크 오류는 `logger.exception` 으로 stderr 에만 남고, 도구는 빈 목록(또는 앞 페이지까지의 일부)을 정상 결과로 돌려준다. `expected_errors` 가 `DartAPIError` 를 `ToolError` 로 바꾸도록 짜여 있지만(mcp_server.py:87) 목록 경로에서는 그 예외가 여기까지 오지 않는다. 모델은 stderr 를 보지 못하므로 "최근 공시가 없습니다"라고 단정한다. CLAUDE.md 의 "조용한 0건보다 예외", "`search_disclosures*` 엄격 / `scrape_disclosures` 관용(폴링용)을 섞지 않는다"와 어긋난다 — MCP 도구는 폴링이 아니라 일회성 질의다.
- 실패 시나리오:
  1. 사용자가 MCP 설정에 오타 난 키를 넣음 → "오늘 코스닥 유상증자 공시 알려 줘" → `recent_disclosures(keyword="유상증자", market="kosdaq", days=0)` → `list.json` 이 `{"status":"010"}` → 빈 목록 → 모델: "오늘 코스닥 유상증자 공시는 없습니다."
  2. 키는 맞고 종목도 줬지만 회사 목록이 이미 캐시된 뒤(두 번째 질문부터) DART 가 점검(800) → 같은 빈 결과.
  3. 10년치 회사별 검색이 50페이지 중 30페이지에서 타임아웃 → 앞 29페이지만 돌려주고 `limit` 안쪽은 정상처럼 보인다(최신순이라 상위 30건은 맞을 수 있지만 오래된 구간을 묻는 질문은 틀린다).
- 수정 제안: 일회성 조회는 엄격하게. `scrape_disclosures` 에 `strict` 인자를 두고 `recent_disclosures` 가 기본 엄격으로 부르게 한다(`watch` 만 `strict=False`, cli.md R1 과 같은 수정).

  ```python
  # before (queries.py:121)
  items = await dart.scrape_disclosures(bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls)
  # after
  items = await dart.scrape_disclosures(bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls,
                                        strict=strict)   # recent_disclosures(..., strict=True)
  ```
  그러면 mcp_server.py:87 의 `DartAPIError` 매핑이 실제로 쓰이고 모델이 "010 등록되지 않은 키"를 읽는다.
- 확신도: CONFIRMED(dart.py:237-239 → 417-421 → queries.py:121 → mcp_server.py:127 추적).

### M2. Low — 네트워크 오류·손상된 zip 은 원인이 숨겨진 일반 오류가 된다

- 위치: mcp_server.py:87
- 문제: `httpx.HTTPError`(연결 실패, 타임아웃, 재시도 소진한 5xx)와 `zipfile.BadZipFile` 은 매핑 튜플에 없어, 주석(mcp_server.py:80)대로 SDK 가 메시지를 숨긴다. 모델은 일시 장애인지 인자 문제인지 구분하지 못해 같은 호출을 반복하거나 포기한다. 메시지 속 키는 이미 가려지므로(base.py:136, base.py:147) 그대로 보여 줘도 안전하다.
- 수정 제안:

  ```python
  # before
  except (ValueError, DartAPIError, DartQuotaExceededError) as e:
      raise ToolError(str(e)) from e
  # after
  except (ValueError, DartAPIError, DartQuotaExceededError) as e:
      raise ToolError(str(e)) from e
  except (httpx.HTTPError, zipfile.BadZipFile) as e:
      raise ToolError(f"DART request failed ({type(e).__name__}): {e}. Retry later.") from e
  ```
- 확신도: CONFIRMED(매핑 누락). 숨김 동작 자체는 SDK 구현에 달린 PLAUSIBLE(코드 주석이 근거).

### M3. Low — `limit`·`max_chars` 상한이 없어 한 번에 거대한 결과를 모델 컨텍스트에 넣을 수 있다

- 위치: mcp_server.py:100, mcp_server.py:131
- 문제: `limit` 은 1 이상만, `max_chars` 도 1 이상만 검사한다(queries.py:102-103, queries.py:141-142). 모델이 "전부 보여 줘"를 `limit=100000, days=3660` 이나 `max_chars=10000000` 으로 옮기면 수천 행(행당 약 300바이트) 또는 사업보고서 전문(수 MB)이 한 결과로 돌아온다. 컨텍스트 초과·비용 폭증, 클라이언트에 따라 결과 크기 제한 오류. 회사별 10년 검색은 페이지당 1호출이라 할당량도 수십 호출 쓴다.
- 수정 제안:

  ```python
  # after (도구 함수 첫 줄)
  if limit > 200:
      raise ToolError("limit is at most 200; narrow with keyword or days")
  if max_chars > 50_000:
      raise ToolError("max_chars is at most 50000; read in parts")
  ```
  `read_disclosure` 에 `offset: int = 0` 을 더하면 "처음부터 다시 받기" 없이 이어 읽을 수 있다.
- 확신도: CONFIRMED.

### M4. Nit — 도구 독스트링이 한도 숫자를 하드코딩한다

- 위치: mcp_server.py:109-110 (`Up to 3660 with a ticker, up to 7 for the whole market`)
- 문제: `_INSTRUCTIONS` 는 상수를 f-string 으로 쓰는데(mcp_server.py:36-37) 독스트링은 숫자를 박아 두었다. `MAX_COMPANY_DAYS`·`MAX_DAYS` 를 바꾸면 모델이 보는 스키마 설명만 틀린 채 남는다. 독스트링은 f-string 이 될 수 없으므로 등록 전에 `recent_disclosures_tool.__doc__ = ...format(...)` 로 채우거나 테스트로 일치를 확인한다.
- 확신도: CONFIRMED.

### M5. Nit — 동시 첫 호출이 회사 목록을 중복으로 받는다

- 위치: mcp_server.py:117 (→ companies.py:116-120)
- 문제: 캐시가 비었을 때 두 도구 호출이 겹치면 둘 다 3.6MB zip 을 받고 할당량을 2회 쓴다. 결과에는 영향이 없다.
- 수정 제안: `companies.py` 에 `asyncio.Lock` 을 두어 한 번만 받게 한다.
- 확신도: PLAUSIBLE(클라이언트가 도구를 병렬로 부를 때만).

### M6. Nit — `mcp` 1.x 가 설치돼 있으면 "extra 를 설치하라"는 오해를 부르는 메시지

- 위치: mcp_server.py:51-58
- 문제: 패키지는 있는데 v2 의 `mcp.server.mcpserver`·`mcp_types` 가 없으면 `ImportError` 가 나고 "needs the mcp extra" 를 찍는다. `pip install 'krx-news-client[mcp]'` 가 이미 다른 프로젝트 때문에 고정된 1.x 를 못 올리는 상황에서는 원인이 드러나지 않는다. `krx-news doctor` 도 `find_spec("mcp")` 만 보고 "설치됨"이라 한다(doctor.py:133).
- 수정 제안: `raise SystemExit(f"... needs mcp>=2 (found: {e}) -- pip install -U 'krx-news-client[mcp]'")`.
- 확신도: PLAUSIBLE(1.x 에 해당 모듈이 없다는 전제).

### M7. Nit — `main` 이 Ctrl+C 를 처리하지 않는다

- 위치: mcp_server.py:170
- 문제: 터미널에서 직접 띄워 시험하다 Ctrl+C 를 누르면 `KeyboardInterrupt` 트레이스백이 나온다. 클라이언트가 띄우는 정상 사용에서는 거의 보이지 않는다.
- 수정 제안: `try: build_server().run("stdio") except KeyboardInterrupt: return 130`.
- 확신도: PLAUSIBLE(SDK 가 자체 처리하는지에 달림).

### 점검했고 문제없던 것

- 뉴스 도구 부재: 설계 결정(이용 조건). 결함 아님.
- 키 노출: 도구 결과·오류 메시지·로그 어디에도 키 값이 들어가지 않는다(5절 끝).
- 키 없이 기동: 서버는 뜨고 호출 시 설명이 담긴 `ToolError` 를 낸다 — 클라이언트 UX 측면에서 합리적이다.
- `functools.wraps` 덕에 래퍼를 거쳐도 입력 스키마가 원래 시그니처에서 만들어진다(test_cli_mcp.py:247-264 가 키워드 인자로 호출해 확인).
- `ToolAnnotations` 가 두 도구 모두 읽기 전용으로 표시된다(test_cli_mcp.py:236-239).
- 도구 호출마다 `async with` 로 스크레이퍼를 닫아 연결이 새지 않는다(mcp_server.py:117, mcp_server.py:139).
- `website_url` 앵커가 README 제목과 맞다(README.md:95, README.md:12 의 같은 앵커 링크).
- `--version` 이 서버를 띄우지 않고 stdout 에 찍고 끝난다 — stdio 프로토콜과 섞이지 않는다.
- `build_server` 의 `dart_factory` 주입이 테스트 가능성을 준다. 기본값 `DartScraper.from_env` 는 정의 시점에 바인딩되지만 호출 시점에 환경을 읽으므로 문제없다.

## 8. 테스트 커버리지

| 테스트 | 덮는 동작 |
|---|---|
| tests/test_cli_mcp.py::test_mcp_lists_only_dart_tools | 도구가 정확히 두 개, 둘 다 `read_only_hint` (mcp_server.py:69, 92, 129) |
| tests/test_cli_mcp.py::test_mcp_recent_and_read | `recent_disclosures`(종목+키워드) → `read_disclosure` 왕복, structured content 모양 (mcp_server.py:94-140) |
| tests/test_cli_mcp.py::test_mcp_recent_by_company_name_over_a_year | 회사명 + `days=365`, `corp_code` 로 회사별 검색 |
| tests/test_cli_mcp.py::test_mcp_unknown_company_name_suggests | `ValueError` → `ToolError`, 후보 이름이 모델에 보임 (mcp_server.py:87-88) |
| tests/test_cli_mcp.py::test_mcp_missing_key_explains | 팩토리 `ValueError` → `_MISSING_KEY` (mcp_server.py:71-75) |
| tests/test_cli_mcp.py::test_mcp_has_briefing_prompt | 프롬프트 목록이 `["disclosure_briefing"]` |
| tests/test_cli_mcp.py::test_server_json_matches_package | 레지스트리 메타데이터 버전·실행 인자 일치 |
| tests/test_cli_mcp.py::test_readme_carries_mcp_registry_name | README 의 `mcp-name` 줄 |

테스트가 없는 분기:

- `DartAPIError`·`DartQuotaExceededError` → `ToolError`(mcp_server.py:87). 원문 014·할당량 020 목 응답으로 `read_disclosure`·`recent_disclosures` 를 불러 `is_error` 와 메시지를 확인.
- `read_disclosure` 의 잘못된 `rcept_no`·`max_chars` 자르기 안내 문구(MCP 경유).
- 프롬프트 렌더링(`get_prompt("disclosure_briefing", {"ticker": "005930"})` 의 문구에 `days=7` 이 들어가는지).
- `main(["--version"])` 출력과 반환값 0.
- `_INSTRUCTIONS` 가 서버 초기화 결과에 실리는지, 그리고 독스트링 숫자와 `MAX_*` 상수 일치(M4).
- M1 을 고친다면: 전 시장 조회에 `{"status":"010"}` 을 돌려주는 목으로 `is_error` 가 참인지.
- M2 를 고친다면: `httpx.ConnectError` 를 내는 목으로 메시지에 원인이 보이는지.
