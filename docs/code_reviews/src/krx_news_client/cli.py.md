# src/krx_news_client/cli.py

기준 커밋: ed3ccab

## 1. 역할

`krx-news` 터미널 명령의 전부다. 하위 명령 `news`·`watch`·`dart`·`doc`·`search`·`doctor`·`mcp` 를 표준 라이브러리 `argparse` 로 해석하고(cli.py:14, cli.py:296-359), 각 명령을 `asyncio.run` 한 번으로 실행한 뒤 결과를 사람이 읽는 줄·JSON·CSV 로 내보낸다(cli.py:385-409). 라이브러리 계층(`queries`·스크레이퍼)을 얇게 감싸는 표현 계층이며, 데이터 로직은 `queries.py` 와 스크레이퍼에 있다.

### 누가 부르나

- 콘솔 스크립트 두 개가 같은 함수를 가리킨다: `krx-news = "krx_news_client.cli:main"`(pyproject.toml:35), `krx-news-client = "krx_news_client.cli:main"`(pyproject.toml:37). 두 번째는 `uvx krx-news-client` 가 설치 없이 돌게 하려는 것이다(pyproject.toml:36).
- MCP 레지스트리 메타데이터(server.json:19-25, server.json:37-42)는 `uvx --from krx-news-client[mcp]==0.6.1 krx-news-client mcp` 로 실행하게 되어 있어, 레지스트리 경유 MCP 서버도 이 모듈의 `main(["mcp"])` → `_cmd_mcp` 를 거친다(test_cli_mcp.py:330 주석).
- `python -m krx_news_client.cli` 는 cli.py:412-413 의 `__main__` 가드로 돈다. 패키지에 `__main__.py` 는 없어 `python -m krx_news_client` 는 동작하지 않는다.
- 다른 모듈이 비공개 함수 `_version` 을 가져다 쓴다: doctor.py:47(지연 import), mcp_server.py:60·mcp_server.py:166(지연 import).
- 테스트는 `main`·`watch_once`·`build_parser` 를 직접 import 한다(test_cli_mcp.py:14, test_cli_mcp.py:309, test_frame.py:26, test_companies.py:23, test_doctor.py:106·134).

### 무엇을 import 하나

최상위 import(모듈 로드 시):

| 줄 | 대상 | 용도 |
|---|---|---|
| cli.py:19-26 | `argparse`·`asyncio`·`csv`·`json`·`os`·`sys`·`Sequence`·`TextIO` | 인자 해석·이벤트 루프·출력 |
| cli.py:28 | `Deduplicator` | `watch` 의 "처음 본 것만" |
| cli.py:29 | `DART_SIGNUP`·`key_setup_hint`·`run_doctor` (doctor.py) | 키 없음 안내·`doctor` 명령 |
| cli.py:30 | `KST`·`Disclosure`·`NewsArticle` | 시각 변환·타입 분기 |
| cli.py:31-40 | `MARKETS`·`MAX_COMPANY_DAYS`·`MAX_DAYS`·`MAX_TICKERS_PER_COMPANY_SEARCH`·`disclosure_row`·`disclosure_text`·`recent_disclosures`·`ticker_codes` | DART 조회 공통 로직(queries.py) |
| cli.py:41 | `DartAPIError`·`DartQuotaExceededError`·`DartScraper` | DART |
| cli.py:42 | `NaverAPIError`·`NaverNewsScraper` | 네이버 검색 |
| cli.py:43 | `FEEDS`·`YonhapFeedError`·`YonhapScraper` | 연합뉴스 RSS |

지연 import(함수 안):

- `importlib.metadata.PackageNotFoundError`·`version` — `_version` 안(cli.py:60).
- `krx_news_client.mcp_server.main` — `_cmd_mcp` 안(cli.py:291). `mcp` 선택 의존성을 `krx-news mcp` 를 부를 때만 읽게 하려는 것이다.

doctor.py 는 cli.py 를 최상위에서 import 하지 않고 `_version` 만 함수 안에서 가져가므로(doctor.py:46-49) 순환 import 는 생기지 않는다.

### 모듈 상수

| 이름 | 줄 | 값 | 뜻 |
|---|---|---|---|
| `MIN_WATCH_INTERVAL` | cli.py:46 | `30` | `watch --interval` 하한(초). 연합뉴스 RSS 예의 |
| `MIN_DART_INTERVAL` | cli.py:48 | `120` | `watch --dart-interval` 하한(초). DART 일한도 보호 |
| `DEFAULT_LIMITS` | cli.py:106 | `{"news": 20, "dart": 30, "search": 20}` | 화면·JSON 기본 최대 건수. `--csv` 는 `-n` 이 없으면 전부 |
| `ARTICLE_FIELDS` | cli.py:109-110 | `id, source, title, url, summary, tickers, published_at, original_url` | 기사 JSON·CSV 열 |
| `DISCLOSURE_FIELDS` | cli.py:112-113 | `rcept_no, date, company, ticker, title, market, is_correction, url` | 공시 CSV 열(`disclosure_row` 키 순서와 같음, queries.py:155-164) |
| `_COMMANDS` | cli.py:362-369 | 명령 이름 → 코루틴 함수 | `mcp` 는 없다(동기 경로, cli.py:397-398) |

## 2. 공개 인터페이스

### 2.1 최상위 파서 (cli.py:297-305)

- `prog="krx-news"`, 설명 "한국 증시 뉴스·DART 공시를 터미널에서. 인자 없이 실행하면 연합뉴스 마켓+ 최신 기사."(cli.py:299-301), 맺음말 예시 `krx-news watch -t 삼성전자 000660 | krx-news dart -t 현대자동차 -d 90`(cli.py:302).
- `--version`: `action="version"`, 문자열 `krx-news <버전>`(cli.py:304). 버전은 파서를 만들 때마다 `_version()` 으로 읽는다.
- 하위 명령 `dest="command"`(cli.py:305). `required` 는 걸지 않았지만 `main` 이 첫 인자가 없거나 옵션이면 `news` 를 앞에 붙이므로(cli.py:392-393) 실제로 `command` 가 `None` 인 채 실행되는 경로는 없다(`-h`·`--help`·`--version` 은 argparse 가 먼저 종료시킨다).

공통 옵션 도우미:

- `ticker_arg(p)`(cli.py:307-310): `--ticker`/`-t`, `nargs="+"`, `default=[]`, `metavar="CODE"`. 도움말 "6자리 종목코드나 DART 회사명(여럿 가능), 예: 005930 삼성전자. 회사명은 DART_API_KEY 가 있어야 풉니다".
- `common(p, command, *, csv_file=True)`(cli.py:312-319): `--limit`/`-n`(`type=int`, `default=None`, 도움말 "최대 건수 (기본 N, --csv 는 전부)", N 은 `DEFAULT_LIMITS[command]`), 상호 배타 그룹 안에 `--json`(`store_true`)과 `csv_file=True` 일 때만 `--csv FILE`(문자열 경로, 도움말 "CSV 파일로 저장 (엑셀에서 바로 열리는 UTF-8 BOM)"). `--json` 과 `--csv` 를 같이 주면 argparse 가 종료 코드 2 로 거절한다(test_frame.py:109).

### 2.2 하위 명령

| 명령 | 위치 | 인자·옵션 (이름, 타입, 기본값, 제약) | 실행 함수 |
|---|---|---|---|
| `news` | cli.py:321-324 | `--feed`/`-f` `nargs="+"`, `choices=sorted(FEEDS)` = `economy`·`industry`·`market`·`news`(yonhap.py:37-42), 기본 없음 → 실행 시 `["market"]`; `-t`; `-n`(기본 20, `--csv` 면 전부); `--json` \| `--csv FILE` | `_cmd_news` |
| `watch` | cli.py:326-334 | `--feed`/`-f`(위와 같음); `-t`; `--interval`/`-i` `int` 기본 60(실행 시 30 미만이면 거절); `--dart-interval` `int` 기본 300(120 미만 거절); `--limit`/`-n` `int` 기본 10 "시작할 때 보여 줄 최근 건수"; `--backlog` "시작할 때 피드 전체"; `--once` "한 바퀴만" | `_cmd_watch` |
| `dart` | cli.py:336-345 | `-t`; `--keyword`/`-k` 문자열(제목 부분 일치); `--days`/`-d` `int` 기본 1(0=오늘만, 전 종목 최대 `MAX_DAYS`=7, 종목 10개 이하면 최대 `MAX_COMPANY_DAYS`=3660 — 검증은 queries.py:94-101); `--market`/`-m` `choices=sorted(MARKETS)` = `etc`·`konex`·`kosdaq`·`kospi`; `--corrections` 정정·첨부 포함; `-n`(기본 30, `--csv` 면 전부); `--json` \| `--csv FILE` | `_cmd_dart` |
| `doc` | cli.py:347-349 | 위치 인자 `rcept_no`(14자리 접수번호, 검증은 queries.py:139-140); `--max-chars` `int` 기본 8000(1 미만이면 queries.py:141-142 에서 `ValueError`) | `_cmd_doc` |
| `search` | cli.py:351-355 | 위치 인자 `query`; `-t`; `-n`(기본 20, 1~1099 검증은 naver.py:186-187); `--json` 만. `--csv` 는 네이버 약관(저장 금지) 때문에 일부러 없다(cli.py:354) | `_cmd_search` |
| `doctor` | cli.py:357 | 인자 없음 | `run_doctor(out)` (cli.py:368) |
| `mcp` | cli.py:358 | 인자 없음 | `_cmd_mcp` (cli.py:397-398) |

인자 없이 `krx-news` 를 부르거나 첫 인자가 `-` 로 시작하는 옵션이면(단 `-h`·`--help`·`--version` 제외) `news` 를 붙인다(cli.py:392-393). 그래서 `krx-news -t 005930 --json` 은 `krx-news news -t 005930 --json` 과 같다.

### 2.3 공개 함수

- `main(argv: Sequence[str] | None = None, out: TextIO | None = None) -> int`(cli.py:385). 종료 코드를 돌려준다. `out` 은 정상 출력 스트림이고, 오류 한 줄은 `out` 이 아니라 항상 `sys.stderr` 로 간다(cli.py:404, cli.py:408).
- `build_parser() -> argparse.ArgumentParser`(cli.py:296). README 명령 예시 검증 테스트가 쓴다(test_cli_mcp.py:308-319).
- `watch_once(yna, dart, seen, codes, feeds) -> list[NewsArticle | Disclosure]`(cli.py:225-242). 폴링 한 바퀴. 테스트가 직접 부른다(test_cli_mcp.py:217-222).
- 상수 `MIN_WATCH_INTERVAL`·`MIN_DART_INTERVAL`·`DEFAULT_LIMITS`·`ARTICLE_FIELDS`·`DISCLOSURE_FIELDS`. 테스트가 `DEFAULT_LIMITS` 를 monkeypatch 한다(test_frame.py:124).

### 2.4 종료 코드

| 코드 | 언제 | 어디서 |
|---|---|---|
| 0 | 성공. 결과가 0건이어도 0 | 각 `_cmd_*` 의 `return 0` |
| 0 / 1 | `doctor`: 켜 둔 것이 하나라도 동작하지 않으면 1 | doctor.py:156-160 |
| 1 | `DartAPIError`·`DartQuotaExceededError`·`NaverAPIError` | cli.py:406-409 |
| 1 | `SystemExit("krx-news: ...")`: DART 키 없음(`dart`·`doc`), `watch` 간격 하한 위반 | cli.py:141, cli.py:247, cli.py:249-251 (문자열 인자 `SystemExit` 는 인터프리터가 stderr 에 찍고 1 로 끝낸다) |
| 1 | `mcp` 선택 의존성 없음(`SystemExit` 문자열) | mcp_server.py:56-58 |
| 2 | `ValueError`(잘못된 종목·일수·건수·접수번호, 이름 풀이에 키 없음, 네이버 키 없음 `NaverKeyMissingError`, 없는 원문, JSON 파싱 오류 등) | cli.py:403-405 |
| 2 | argparse 사용법 오류(없는 명령·옵션, 잘못된 `choices`, `--json`+`--csv`) | argparse 내부 `SystemExit(2)` |
| 130 | `KeyboardInterrupt`(Ctrl+C) | cli.py:401-402 |
| 1 + 트레이스백 | 잡지 않는 예외: `httpx.HTTPError`(네트워크·5xx 재시도 소진), `OSError`(CSV 경로), `BrokenPipeError` 등 | cli.py:399-409 밖 |

## 3. 데이터 흐름

### 3.1 공통 진입 (`main`, cli.py:385-409)

```mermaid
flowchart TD
    A[argv, out] --> B{out is None?}
    B -- yes --> C[_tolerate_unencodable stdout/stderr<br/>cli.py:387-388]
    B -- no --> D
    C --> D[out = out or sys.stdout<br/>argv = sys.argv[1:] or argv]
    D --> E{argv 비었거나 첫 인자가 옵션?<br/>cli.py:392}
    E -- yes --> F[argv = news + argv]
    E -- no --> G
    F --> G[parser.parse_args<br/>cli.py:394]
    G --> H{command in DEFAULT_LIMITS<br/>and limit None and not csv?}
    H -- yes --> I[args.limit = 기본값<br/>cli.py:396]
    H -- no --> J
    I --> J{command == mcp?}
    J -- yes --> K[_cmd_mcp → mcp_server.main [] <br/>cli.py:397-398]
    J -- no --> L[asyncio.run _COMMANDS command<br/>cli.py:400]
    L --> M{예외}
    M -- KeyboardInterrupt --> N[130]
    M -- ValueError --> O[stderr 한 줄, 2]
    M -- Dart/Naver/Yonhap 오류 --> P[stderr 한 줄, 1]
    M -- 없음 --> Q[명령의 반환값]
```

### 3.2 `news` (`_cmd_news`, cli.py:156-175)

1. `-t` 값 → `_codes`(cli.py:157, cli.py:144-153) → `queries.ticker_codes`(queries.py:54-66). 전부 코드 꼴이면 요청 없이 6자리로 정규화·중복 제거, 이름이 섞이면 `DART_API_KEY` 가 있을 때만 DART `corpCode.xml`(dart.py:305, `https://opendart.fss.or.kr/api/corpCode.xml`)을 받아 푼다(companies.py:114-121, 하루 캐시). 키가 없으면 `ValueError`(queries.py:63-64) → 종료 코드 2.
2. `YonhapScraper().scrape_news(args.feed or ["market"])`(cli.py:158-159). 피드마다 `GET https://www.yna.co.kr/rss/{feed}.xml`(yonhap.py:34, yonhap.py:124). **관용 모드**(`strict` 기본 False, yonhap.py:94)라 피드 실패는 로그만 남기고 건너뛴다(yonhap.py:109-115). 결과는 id 중복 제거·최신순(yonhap.py:116-118).
3. 코드가 있으면 `codes & set(a.tickers)` 로 거른다(cli.py:160-161). `tickers` 는 제목·요약의 `회사명[005930]` 표기에서 뽑힌 것이다(yonhap.py:57-63, yonhap.py:154).
4. `articles[: args.limit]`(cli.py:162). `--csv` 이고 `-n` 이 없으면 `limit` 이 `None` 이라 전부.
5. 출력:
   - `--json`: `_article_json` 리스트를 `json.dump(..., ensure_ascii=False, indent=2)` + 개행(cli.py:163-165, cli.py:120-122). 각 객체는 `ARTICLE_FIELDS` 8개 키, `source` 는 `"yonhap"`, `tickers` 는 배열, `published_at` 은 `+09:00` 붙은 ISO 문자열(`model_dump(mode="json")`, cli.py:117).
   - `--csv FILE`: 같은 dict 를 `_write_csv` 로(cli.py:166-168). UTF-8 BOM(`utf-8-sig`), `newline=""`, 헤더 `ARTICLE_FIELDS`, `tickers` 는 공백으로 이어 붙인 문자열(cli.py:132). 끝나면 `out` 에 "N건을 FILE 에 저장했습니다."(cli.py:134).
   - 화면: 기사마다 `_article_line` 두 줄(cli.py:169-171). 0건이면 "조건에 맞는 기사가 지금 피드에 없습니다."(cli.py:172-173). 마지막에 항상 "출처: 연합뉴스 RSS (비상업적 개인 용도)"(cli.py:174).

### 3.3 `dart` (`_cmd_dart`, cli.py:178-200)

1. `_dart_from_env()`(cli.py:179, cli.py:137-141) → `DartScraper.from_env()` 가 `DART_API_KEY`·`DART_API_KEY_2`·`DART_API_KEY_3` 를 읽는다(dart.py:33, dart.py:174-176). 없으면 `SystemExit` 로 OS별 설정 안내(종료 코드 1).
2. `queries.recent_disclosures(dart, tickers=args.ticker, keyword, days, market, include_corrections=args.corrections, limit=args.limit)`(cli.py:180-188).
   - 인자 검증: 종목 꼴(queries.py:93), 일수 범위(queries.py:96-101), `limit ≥ 1`(queries.py:102-103), 시장 이름(queries.py:104, queries.py:45-51). 위반은 요청 전에 `ValueError` → 2.
   - 종목 1~10개: `corpCode.xml` 로 회사 목록(캐시) → 회사별 `GET /api/list.json?corp_code=...`(queries.py:108-118, dart.py:228).
   - 종목 없음 또는 11개 이상: 전체 시장 `list.json` 을 페이지 끝까지(queries.py:119-121).
   - 두 경우 모두 `DartScraper.scrape_disclosures` 를 쓰므로 **관용 경로**다: 할당량(020) 외의 DART 오류·네트워크 오류는 로그만 남기고 그때까지 모은 행을 돌려준다(dart.py:410-421). 7절 R1 참고.
   - 종목·키워드·정정 필터 후 `rcept_no` 역순, `limit` 자르기(queries.py:122-131).
3. 출력:
   - `--json`: `disclosure_row` 리스트(cli.py:189-191). 키 `rcept_no`·`date`(접수일 `YYYY-MM-DD`)·`company`·`ticker`·`title`(공백 접음)·`market`(DART `corp_cls` Y/K/N/E)·`is_correction`(bool)·`url`(queries.py:153-164).
   - `--csv FILE`: 같은 dict, 열 `DISCLOSURE_FIELDS`, `is_correction` 은 `True`/`False` 문자열(cli.py:192-194).
   - 화면: `_disclosure_line` 두 줄씩(cli.py:195-197), 0건이면 "조건에 맞는 공시가 없습니다."(cli.py:198-199). 출처 줄은 없다.

### 3.4 `doc` (`_cmd_doc`, cli.py:203-207)

`_dart_from_env()` → `queries.disclosure_text(dart, rcept_no, max_chars)`(cli.py:205). 접수번호 14자리 숫자·`max_chars ≥ 1` 검증(queries.py:139-142) → `GET /api/document.xml?rcept_no=...`(dart.py:344-346) → zip 안 파일마다 `## 파일명` + 태그 걷어낸 본문을 빈 줄로 이어 붙이고 `max_chars` 에서 잘라 "[... N자 생략 -- max_chars 를 늘려 더 읽기]" 를 붙인다(queries.py:146-149). 없는 접수번호(013)는 `ValueError("DART has no document ...")`(queries.py:144-145) → 2, 그 밖의 DART 상태(예: 014 파일 없음)는 `DartAPIError` → 1(test_cli_mcp.py:195-201). 결과 문자열을 `print` 한 번으로 `out` 에 쓴다(cli.py:206).

### 3.5 `search` (`_cmd_search`, cli.py:210-222)

1. `-t` → `_codes` → 코드 리스트, 비면 `None`(cli.py:211).
2. `NaverNewsScraper.from_env()`(cli.py:212): `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`(naver.py:41-42, naver.py:117-119). 없으면 `NaverKeyMissingError`(`ValueError` 하위, naver.py:68) → 2.
3. `search_news(args.query, limit=args.limit, tickers=tickers)`(cli.py:213) → `GET https://openapi.naver.com/v1/search/news.json`(naver.py:40) 을 `display` 100 단위로 넘긴다(naver.py:191-210). 키는 헤더 `X-Naver-Client-Id`/`-Secret` 으로 간다(naver.py:151-154). HTTP 오류는 `NaverAPIError`(`RuntimeError` 하위) → 1.
4. 출력: `--json` 이면 `_article_json` 리스트(cli.py:214-216). 화면이면 `_article_line` 들 뒤에 "출처: 네이버 검색 API -- 원문 링크를 함께 표시하고 결과를 저장하지 마세요."(cli.py:217-221). `--csv` 는 없다(설계).

### 3.6 `watch` (`_cmd_watch`, cli.py:245-287 / `watch_once`, cli.py:225-242)

```mermaid
sequenceDiagram
    participant U as 사용자
    participant W as _cmd_watch
    participant O as watch_once
    participant Y as YonhapScraper
    participant D as DartScraper
    participant S as Deduplicator
    U->>W: watch -t ... -i 60 --dart-interval 300
    W->>W: 간격 하한 검사 (cli.py:246-251)
    W->>W: _codes(-t) (cli.py:252)
    W->>D: DART_API_KEY 있으면 from_env (cli.py:255-256)
    W->>U: 머리줄 bold (cli.py:258-260)
    loop 매 interval 초
        W->>W: poll_dart = 마지막 DART 폴링 후 dart_interval 지남? (cli.py:266)
        W->>O: watch_once(yna, dart 또는 None, seen, codes, feeds)
        O->>Y: scrape_news(feeds) 관용 (cli.py:234)
        O->>S: filter_new(기사) → 종목 필터 (cli.py:234-236)
        O->>D: recent_disclosures(tickers=sorted(codes), days=0, limit=None) (cli.py:239)
        O->>S: filter_new(공시) (cli.py:240)
        O-->>W: (published_at, rcept_no) 오름차순 (cli.py:241)
        W->>W: 첫 바퀴이고 --backlog 아니면 뒤 limit 건만 (cli.py:272-273)
        W->>U: 한 건씩 print(flush=True) (cli.py:274-280)
        W->>W: --once 면 0 반환 (cli.py:282-283)
        W->>W: asyncio.sleep(interval) (cli.py:284)
    end
    U-->>W: Ctrl+C → 작업 취소 → finally 에서 dart.close (cli.py:285-287) → main 이 130
```

- 기사 쪽은 매 바퀴, DART 쪽은 `last_dart` 가 `-inf` 로 시작해 첫 바퀴에 바로 폴링하고(cli.py:263), 이후 `loop.time()` 기준 `dart_interval` 이 지났을 때만 폴링한다(cli.py:266-268).
- DART 는 오늘 것만(`days=0`) 본다(cli.py:238-239). 종목이 1~10개면 회사별 `list.json`, 없거나 11개 이상이면 전체 시장(queries.py:94, queries.py:108-121). 정정 공시는 `recent_disclosures` 기본값(`include_corrections=False`)으로 빠진다(test_cli_mcp.py:208).
- 중복 제거 키는 기사 `id`(source:url 해시), 공시 `dart:<rcept_no>`(dedup.py:20-24). 종목 필터에 걸러진 기사도 `filter_new` 가 이미 본 것으로 기록한다(cli.py:234-236).
- 정렬 키에서 기사에는 `rcept_no` 가 없어 `""` 를 쓴다(cli.py:241). 공시 시각은 접수일 00:00 KST 라 같은 날 기사보다 앞에 놓인다.

### 3.7 `doctor`·`mcp`

- `doctor`: `_COMMANDS["doctor"]` 가 `run_doctor(out)` 코루틴을 돌려주고(cli.py:368) `asyncio.run` 이 실행한다. 흐름은 doctor.py.md 참고.
- `mcp`: `asyncio.run` 밖에서 `mcp_server.main([])` 를 부른다(cli.py:290-293, cli.py:397-398). 빈 리스트를 넘겨 `krx-news` 의 argv 가 MCP 쪽 파서로 새지 않게 한다. MCP 서버는 실제 stdio 를 쓰며 `out` 은 무시된다.

### 3.8 읽는 환경변수

| 변수 | 어디서 | 효과 |
|---|---|---|
| `NO_COLOR` | cli.py:72 | 비어 있지 않으면 색 끔 |
| `DART_API_KEY` | cli.py:148, cli.py:255 | 있으면 회사명 풀이·`watch` 공시 폴링. `_2`·`_3` 은 여기서 보지 않는다(7절 R8) |
| `DART_API_KEY`·`_2`·`_3` | `DartScraper.from_env`(dart.py:174-176) | `dart`·`doc`·`_codes`·`watch` 의 실제 키 |
| `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET` | `NaverNewsScraper.from_env`(naver.py:117-119) | `search` |

## 4. 함수·클래스별 상세

### `_dart_key_help()` — cli.py:51-56

DART 키 없음 안내 세 줄을 만든다: "DART_API_KEY 가 없습니다. 발급: {DART_SIGNUP}", `key_setup_hint(['DART_API_KEY'])`(현재 `sys.platform` 기준, Windows 면 PowerShell `$env:`·`setx`, 그 밖은 `export`, doctor.py:32-43), "넣은 뒤 `krx-news doctor` 로 확인하세요.". 키 값은 들어가지 않는다. 부작용 없음.

### `_version()` — cli.py:59-65

`importlib.metadata.version("krx-news-client")` 를 돌려준다. 설치 메타데이터가 없으면(소스 트리 직접 실행) `"0+unknown"`. 다른 예외는 잡지 않는다. `build_parser`(cli.py:304), doctor.py:47-49, mcp_server.py:60·166 이 쓴다.

### `class _Style` — cli.py:68-87

- `__init__(stream)`(cli.py:71-72): `self.on = stream.isatty() and not os.environ.get("NO_COLOR")`. `StringIO`·파일·파이프면 꺼진다. `NO_COLOR=""`(빈 문자열)은 켜 둔다 — no-color.org 규칙과 같다.
- `_wrap(code, text)`(cli.py:74-75): 켜져 있으면 `ESC[<code>m text ESC[0m`, 아니면 그대로.
- `dim`(2, cli.py:77-78), `bold`(1, cli.py:80-81), `accent`(36 청록, cli.py:83-84), `warn`(33 노랑, cli.py:86-87).
- Windows 레거시 콘솔의 VT 처리 활성화는 하지 않는다(7절 R9).

### `_article_line(a, style)` — cli.py:90-93

`published_at` 을 KST 로 바꿔 `%m-%d %H:%M`(11글자) 로 찍고, 종목이 있으면 청록 `"005930 000660 "` 을 붙인 뒤 제목. 둘째 줄은 13칸 들여쓰기 + 흐린 URL. 종목이 없으면 종목 칸이 통째로 없다. 제목 안 줄바꿈은 손대지 않는다(연합뉴스는 `strip()` 만, yonhap.py:142).

### `_disclosure_line(d, style)` — cli.py:96-102

`[정정] `(노랑, `is_correction` 일 때만), 종목코드(없으면 `------`), 굵은 회사명, 공백을 접은 제목. 날짜는 `published_at.strftime('%m-%d')` 를 **색 입히기 전에** `ljust(11)` 해 기사 줄과 열이 맞는다(cli.py:100). `astimezone` 을 하지 않는데, DART 공시 시각은 이미 KST 00:00 이라(dart.py:438) 문제없다. 둘째 줄은 13칸 + URL.

### `_article_json(a)` — cli.py:116-117

`a.model_dump(mode="json", include=set(ARTICLE_FIELDS))`. 키 순서는 모델 필드 순서(schemas.py:51-70)를 따르며 `ARTICLE_FIELDS` 순서와 우연이 아니라 의도적으로 같다(cli.py:108 주석). `category`·`content`·`author`·`collected_at`·`news_id`·`news_type`·`nation`·`sentiment` 는 빠진다.

### `_emit_json(rows, out)` — cli.py:120-122

`json.dump(rows, out, ensure_ascii=False, indent=2)` 후 개행. 한글을 그대로 쓰므로 출력 스트림 인코딩에 따라 결과 바이트가 달라진다(7절 R10).

### `_write_csv(rows, fields, path, out)` — cli.py:125-134

- `open(path, "w", encoding="utf-8-sig", newline="")`(cli.py:127): BOM 을 써서 한글 엑셀이 UTF-8 로 연다. `newline=""` 은 `csv` 모듈 권장 설정이라 Windows 에서 빈 줄이 끼지 않는다.
- `csv.DictWriter(f, fieldnames=list(fields))` 헤더 후 행마다 리스트 값은 `" ".join` 으로 펴서 쓴다(cli.py:130-133). 행 dict 에 `fields` 밖 키가 있으면 `DictWriter` 기본 `extrasaction="raise"` 로 `ValueError` 가 나지만, 지금 호출부는 `ARTICLE_FIELDS` 로만 덤프하거나(`_article_json`) `disclosure_row` 와 열이 같아 일어나지 않는다.
- 같은 경로의 기존 파일은 묻지 않고 덮어쓴다. 경로 오류·권한 오류(`OSError`)는 잡지 않는다(7절 R4). 셀 값 앞의 `=`·`+`·`-`·`@` 를 무력화하지 않는다(7절 R6).
- 부작용: 파일 쓰기, `out` 에 "N건을 PATH 에 저장했습니다."(cli.py:134).

### `_dart_from_env()` — cli.py:137-141

`DartScraper.from_env()` 의 `ValueError` 를 `SystemExit(f"krx-news: {_dart_key_help()}")` 로 바꾼다. `SystemExit` 는 `asyncio` 태스크에서 그대로 전파되어 `main` 의 `except` 들을 지나 인터프리터까지 간다(테스트는 `pytest.raises(SystemExit)` 로 받는다, test_cli_mcp.py:183-187). 리소스를 만들기 전이라 정리할 것이 없다.

### `_codes(values)` — cli.py:144-153

- 빈 값이면 바로 `[]`(cli.py:146-147).
- `DART_API_KEY` 환경변수가 참이면 `DartScraper.from_env()` 로 스크레이퍼를 만든다(cli.py:148). 공백뿐인 값이면 `from_env` 가 `ValueError` → 2.
- `ticker_codes(values, dart)` 결과(입력 순서, 중복 제거 6자리 코드)를 돌려주고 `finally` 에서 닫는다(cli.py:149-153).
- 이름이 섞였는데 `dart` 가 `None` 이면 `ValueError(_NAMES_NEED_KEY)`(queries.py:63-64, queries.py:29-32) → 2(test_companies.py:209-213). 숫자뿐인 6자리 아님(`12`)은 `check_ticker` 가 `ValueError`(companies.py:54-58) → 2(test_cli_mcp.py:190-192).
- 없는 이름은 후보를 담은 `ValueError`(companies.py:94-96) → 2.

### `_cmd_news(args, out)` — cli.py:156-175

3.2 참고. 분기: JSON(cli.py:163-165) → CSV(cli.py:166-168) → 화면(cli.py:169-174). 0건 처리 문구는 화면에만 있다. 연합뉴스 피드가 전부 실패해도 빈 목록으로 진행해 종료 코드 0 이다(7절 R2). `args.limit` 은 검증하지 않아 `-n 0` 은 0건 문구, `-n -1` 은 마지막 한 건을 버린다(7절 R7).

### `_cmd_dart(args, out)` — cli.py:178-200

3.3 참고. `async with` 로 스크레이퍼를 닫는다. 결과 0건이면 화면에 "조건에 맞는 공시가 없습니다.", JSON 은 `[]`, CSV 는 헤더만 있는 파일. DART 가 오류를 줘도 관용 경로 때문에 같은 0건 출력이 될 수 있다(7절 R1).

### `_cmd_doc(args, out)` — cli.py:203-207

3.4 참고. 출력은 텍스트 한 덩어리. 반환 0.

### `_cmd_search(args, out)` — cli.py:210-222

3.5 참고. 0건일 때 안내 문구가 없고 출처 줄만 나온다(7절 R13). `_codes` 가 회사명을 풀 때는 DART 키가 필요하다.

### `watch_once(yna, dart, seen, codes, feeds)` — cli.py:225-242

- 기사: `seen.filter_new(await yna.scrape_news(feeds))` 로 처음 본 기사만, 그중 `codes` 가 비었거나 종목이 겹치는 것만(cli.py:234-236). `scrape_news` 는 관용 모드라 피드 실패는 로그만 남긴다 — 폴링 루프에는 맞는 선택이다.
- 공시: `dart` 가 있으면 `recent_disclosures(dart, tickers=sorted(codes), days=0, limit=None)`(cli.py:239) 를 `filter_new` 로 거른다(cli.py:240). 여기서 나는 예외(할당량 소진, 회사 목록 하루 갱신 때의 DART·네트워크 오류, DART 목록에 없는 코드의 `ValueError`)는 잡지 않고 올린다(7절 R3).
- `(published_at, rcept_no 또는 "")` 오름차순으로 정렬해 돌려준다(cli.py:241). 오래된 것부터 찍히게 하려는 것이다.

### `_cmd_watch(args, out)` — cli.py:245-287

- 하한 검사: `--interval < 30` → `SystemExit("krx-news: --interval must be at least 30 seconds")`(cli.py:246-247), `--dart-interval < 120` → 비슷한 메시지(cli.py:248-251). 설계상 일부러 거절한다. 종료 코드 1.
- `codes`(cli.py:252), 스타일(cli.py:253), DART 키가 있으면 스크레이퍼(cli.py:254-256), `Deduplicator()`(cli.py:257, 최근 50,000개 기억, dedup.py:42).
- 머리줄: "krx-news watch: {종목 또는 '전 종목'} · 연합뉴스[ + DART 공시 | (DART_API_KEY 를 넣으면 공시도)] · {interval}초마다"(cli.py:258-260).
- 루프(cli.py:265-284): 3.6 참고. 첫 바퀴에서 `--backlog` 가 아니면 `items[-args.limit:]` 만 찍는다(cli.py:272-273) — 나머지는 이미 `seen` 에 기록되어 다시 나오지 않는다. 각 줄은 `flush=True` 로 바로 내보낸다(cli.py:280).
- `--once` 면 첫 바퀴 뒤 0(cli.py:282-283).
- `finally` 에서 DART 스크레이퍼를 닫고(cli.py:285-287), 연합뉴스 스크레이퍼는 `async with` 가 닫는다(cli.py:261).
- Ctrl+C: Python 3.11 `asyncio.run` 은 첫 SIGINT 에 메인 태스크를 취소한다. `asyncio.sleep` 또는 진행 중 HTTP 요청에서 `CancelledError` 가 나고, `finally`·`__aexit__` 의 `await` 는 정상 실행된다. `scrape_news`·`scrape_disclosures` 의 `except Exception` 은 `CancelledError`(BaseException)를 삼키지 않는다. 정리 뒤 `asyncio.run` 이 `KeyboardInterrupt` 를 올리고 `main` 이 130 을 돌려준다(cli.py:401-402). 정리 중 두 번째 Ctrl+C 도 `KeyboardInterrupt` 로 같은 곳에 잡힌다.
- `args.limit` 이 0 이면 `items[-0:]` 가 전체라 백로그를 전부 찍는다(7절 R7).

### `_cmd_mcp(args, out)` — cli.py:290-293

`mcp_server.main([])` 의 반환값을 그대로 돌려준다. `args`·`out` 은 쓰지 않는다. `mcp` 패키지가 없으면 `build_server` 가 `SystemExit("krx-news-client-mcp needs the mcp extra: ...")`(mcp_server.py:55-58).

### `build_parser()` — cli.py:296-359

2.1·2.2 참고. 지역 함수 `ticker_arg`(cli.py:307-310)·`common`(cli.py:312-319)으로 옵션을 붙인다. `-t` 의 `default=[]` 는 파서 인스턴스마다 하나의 리스트 객체지만 코드가 그 리스트를 변경하지 않아 안전하다.

### `_COMMANDS` — cli.py:362-369

`news`·`watch`·`dart`·`doc`·`search` 는 `(args, out) -> Coroutine[int]` 함수, `doctor` 는 `lambda args, out: run_doctor(out)`. 새 명령을 넣을 때 코루틴을 돌려주는지 확인해야 한다(`asyncio.run` 이 코루틴만 받는다). 동기 명령은 `mcp` 처럼 `main` 에서 따로 분기한다.

### `_tolerate_unencodable(stream)` — cli.py:372-382

스트림의 `errors` 가 `"strict"` 이고 `reconfigure` 가 있으면 `errors="replace"` 로 바꾼다(인코딩은 유지). Windows 에서 출력을 파일·파이프로 돌리면 stdout 이 cp949 라 ✓·이모지·일부 한자에서 `UnicodeEncodeError` 가 나고, 그 예외가 `ValueError` 하위라 예전에는 "잘못된 인자"(2)로 끝났다(CHANGELOG.md:49-51). `ValueError`·`OSError` 는 무시한다(cli.py:381). `main` 이 `out` 을 받지 않았을 때만 부른다(cli.py:386-388) — 호출자가 준 스트림은 건드리지 않는다.

### `main(argv=None, out=None)` — cli.py:385-409

3.1 참고. 세부:

- cli.py:392 의 조건은 `not argv or (argv[0].startswith("-") and argv[0] not in {...})` 로 묶인다(`and` 가 `or` 보다 먼저).
- cli.py:395: `getattr(args, "csv", None)` — `search`·`watch`·`doc` 에는 `csv` 속성이 없어 `getattr` 기본값을 쓴다. `watch` 는 `DEFAULT_LIMITS` 에 없어 자기 기본값 10 을 쓴다.
- 오류 한 줄은 `print(f"krx-news: {e}", file=sys.stderr)`. 예외 메시지는 키를 담지 않는다(6절).
- `except` 순서: `KeyboardInterrupt` → `ValueError` → `(DartAPIError, DartQuotaExceededError, NaverAPIError, YonhapFeedError)`. `YonhapFeedError` 는 `ValueError` 하위(yonhap.py:53)라 세 번째 절에 닿지 않는다(7절 R5).

## 5. 오류·예외 모델

| 상황 | 발생 위치 | 사용자가 보는 것 | 종료 코드 |
|---|---|---|---|
| 없는 명령·옵션, `choices` 위반, `--json`+`--csv`, `search --csv` | argparse | 사용법 + 오류(stderr) | 2 |
| `watch -i 5` / `--dart-interval 10` | cli.py:246-251 | `krx-news: --interval must be at least 30 seconds` 등(영문) | 1 |
| `dart`·`doc` 에 DART 키 없음 | cli.py:137-141 | `krx-news: DART_API_KEY 가 없습니다. 발급: ...` + OS별 설정 명령 + doctor 권유 | 1 |
| `-t 삼성전자` 인데 DART 키 없음 | queries.py:63-64 | `krx-news: company names need DART_API_KEY ... or pass 6-digit codes such as 005930` | 2 |
| `-t 12`, `-t 현대차`(없는 이름), `dart`·`watch` 의 `-t 069500`(DART 목록에 없음, 회사별 검색에서만 확인) | companies.py:54-58, 94-96, 89-92 | 한 줄 `ValueError` 메시지(후보 포함) | 2 |
| `dart -d 30`(전 종목), `dart -n 0` | queries.py:96-103 | `days must be between 0 and 7 (...)`, `limit must be positive, got 0` | 2 |
| `dart -m nasdaq` | argparse `choices`(cli.py:343) | 사용법 + invalid choice | 2 |
| `doc 123`, `--max-chars 0` | queries.py:139-142 | `rcept_no must be 14 digits, got '123'` | 2 |
| `doc` 없는 접수번호(013) | queries.py:144-145 | `DART has no document for rcept_no ...` | 2 |
| `doc` 원문 아직 없음(014) 등 DART 오류 상태 | dart.py:333 | `krx-news: DART document error: 014 ...` | 1 |
| DART 모든 키 할당량 소진(020) | dart.py:240-242, dart.py:334-336 | `krx-news: all N configured DART key(s) exhausted daily quota: ...` | 1 |
| `dart`·`watch` 목록 조회 중 020 이외의 DART 오류(010 잘못된 키, 800 점검 등) | dart.py:417-421 에서 삼킴 | stderr 에 로깅 lastResort 의 "DART API request failed (page N), stopping with partial results" + 트레이스백, stdout 에 0건·일부 결과 | 0 |
| `news` 피드 실패 | yonhap.py:111-115 에서 삼킴 | stderr 에 "Failed to scrape Yonhap feed market" + 트레이스백, stdout 에 "조건에 맞는 기사가 지금 피드에 없습니다." | 0 |
| `search` 키 없음 | naver.py:126 | `krx-news: NAVER_CLIENT_ID and NAVER_CLIENT_SECRET not set. Register an app at ...` | 2 |
| `search` 401/403 등 | naver.py:156-157 | `krx-news: Naver search API 401 024: ... -- Register an app ...` | 1 |
| `search` 200 인데 JSON 아님 | naver.py:158 (`JSONDecodeError` ⊂ `ValueError`) | `krx-news: Expecting value: ...` | 2 |
| 네트워크 단절·타임아웃·5xx 재시도 소진(`doc`, 회사 목록, `search`) | base.py:133-154 | 파이썬 트레이스백(메시지 속 `crtfc_key` 는 `***`) | 1 |
| CSV 경로 없음·권한 없음·엑셀이 파일을 잠금 | cli.py:127 | `OSError` 트레이스백 | 1 |
| 파이프가 먼저 닫힘(`krx-news dart --json \| head`) | `print`/`json.dump` | `BrokenPipeError` 트레이스백 | 1 |
| Ctrl+C | 어디서든 `asyncio.run` 안 | 출력 없음 | 130 |
| `mcp` 선택 의존성 없음 | mcp_server.py:55-58 | `krx-news-client-mcp needs the mcp extra: pip install 'krx-news-client[mcp]'` | 1 |

## 6. 키 노출 점검

- DART 키는 URL 쿼리(`crtfc_key`)로만 간다(dart.py:216, dart.py:321). `httpx.HTTPStatusError`·`RequestError` 의 인자는 올리기 전에 `scrub_exception` 이 `crtfc_key=***` 로 바꾼다(base.py:136, base.py:147, redact.py:56-69). 그래서 `main` 이 찍는 한 줄이나 잡지 않은 예외의 트레이스백에도 키 값이 남지 않는다.
- `DartScraper` 생성 시 `install_log_masking()`(dart.py:156)이 httpx·httpcore·base·dart 로거에 필터를 걸어, 관용 경로의 `logger.exception` 출력(로깅 lastResort → stderr)도 가려진다.
- `DartAPIError`·`DartQuotaExceededError` 메시지는 상태 코드와 DART 메시지만 담는다(dart.py:237-242, dart.py:329-336). `from_env` 의 `ValueError` 는 변수 이름만(dart.py:178-181).
- 네이버 키는 헤더로만 가고(naver.py:151-154) `NaverAPIError` 는 상태·코드·서버 메시지만 담는다(naver.py:61-65). `repr` 도 가린다(naver.py:111-112).
- `_dart_key_help` 는 자리표시자 `발급받은값` 만 쓴다(doctor.py:36-37, doctor.py:42).

## 7. 리뷰 소견

심각도 순. "확신도"의 CONFIRMED 는 코드 경로를 끝까지 따라가 확인한 것, PLAUSIBLE 은 실행 환경(OS·외부 서비스)에 달린 것이다.

### R1. Medium — `krx-news dart` 가 DART 오류를 0건으로 보고하고 종료 코드 0

- 위치: cli.py:180-188 → queries.py:114-116, queries.py:121 → dart.py:410-421
- 문제: `recent_disclosures` 는 목록을 **관용 경로** `scrape_disclosures` 로 받는다. 이 메서드는 할당량(020) 외의 모든 예외를 로그만 남기고 삼킨다(dart.py:417-421). 폴링(`watch`)에는 맞지만 일회성 조회(`dart`)에서는 "공시 없음"과 "DART 가 거절함"이 같은 출력이 된다. CLAUDE.md 의 "조용한 0건보다 예외" 방침, "`search_disclosures*` 엄격 / `scrape_disclosures` 관용을 섞지 않는다"와 어긋난다.
- 실패 시나리오: 잘못된 키(`DART_API_KEY=oops`)로 `krx-news dart --json` → `list.json` 이 `{"status":"010"}` → `DartAPIError`(dart.py:239) → 삼킴 → stdout `[]`, 종료 코드 0. 스크립트(`krx-news dart --csv today.csv` 를 cron 으로)는 헤더만 있는 CSV 를 정상으로 받는다. DART 점검(800) 시간에도 같다. 종목을 준 경우 회사 목록(`corpCode.xml`)은 엄격 경로라 첫 호출에서는 오류가 보이지만, 목록이 캐시된 뒤(companies.py:117-118)에는 같은 프로세스 안에서 똑같이 삼켜진다.
- 수정 제안(queries.py·dart.py 쪽, 이 파일은 호출만 바꾼다):

  ```python
  # before (queries.py:121)
  items = await dart.scrape_disclosures(bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls)
  # after: scrape_disclosures 에 strict 를 더하고, 일회성 조회는 엄격
  items = await dart.scrape_disclosures(bgn_de=bgn_de, end_de=end_de, corp_cls=corp_cls,
                                        strict=strict)   # recent_disclosures(..., strict=True)
  # cli.py:239 (watch 만 관용 유지)
  disclosures = await recent_disclosures(dart, tickers=sorted(codes), days=0, limit=None,
                                         strict=False)
  ```
- 확신도: CONFIRMED.

### R2. Medium — `krx-news`(`news`) 가 연합뉴스 실패를 "피드에 기사 없음"으로 보고하고 종료 코드 0

- 위치: cli.py:158-159, cli.py:172-173 (yonhap.py:94, yonhap.py:109-115)
- 문제: `scrape_news` 를 기본 `strict=False` 로 불러 피드 실패가 빈 목록이 된다. 같은 기능의 동기 함수 `get_news` 는 일부러 `strict=True` 를 쓴다(easy.py:64, CHANGELOG.md:12 "피드를 못 읽으면 빈 리스트 대신 예외").
- 실패 시나리오: 오프라인이거나 연합뉴스가 503 → stderr 에 로깅 트레이스백, stdout 에 "조건에 맞는 기사가 지금 피드에 없습니다." 와 출처 줄, 종료 코드 0. `krx-news --json` 은 `[]`, `--csv` 는 "0건을 ... 저장했습니다". `-t 005930` 을 준 사용자는 "관심 종목 기사가 없다"로 읽는다.
- 수정 제안:

  ```python
  # before (cli.py:159)
  articles = await yna.scrape_news(args.feed or ["market"])
  # after
  articles = await yna.scrape_news(args.feed or ["market"], strict=True)
  ```
  그리고 `main` 이 네트워크 오류를 한 줄로 바꾸게 R4 를 함께 고친다. `watch_once`(cli.py:234)는 폴링이라 관용을 유지한다.
- 확신도: CONFIRMED.

### R3. Medium — `watch` 가 하루 한 번 회사 목록 갱신 때의 DART 점검·네트워크 오류로 끝나 버린다

- 위치: cli.py:239 → queries.py:109 → companies.py:117-120 → dart.py:305-307, dart.py:333; `_cmd_watch` 루프(cli.py:265-284)에는 `try/except` 가 없다
- 문제: 종목 1~10개 `watch` 는 매 DART 폴링마다 `load_companies` 를 부르고, 캐시가 24시간(companies.py:26) 지나면 `corpCode.xml` 을 다시 받는다. 이 호출은 엄격 경로라 DART 오류 상태(800 점검 등)는 `DartAPIError`, 네트워크 오류는 `httpx` 예외로 올라온다. 할당량 소진(`DartQuotaExceededError`)도 같다. 어느 것이든 `watch` 전체(뉴스 포함)가 종료 코드 1 또는 트레이스백으로 끝난다. 반면 목록 조회 오류는 관용으로 넘어가므로 같은 루프 안에서 처리 방식이 엇갈린다.
- 실패 시나리오: 월요일 09:00 에 `krx-news watch -t 삼성전자` 를 띄워 둠 → 화요일 09:0x 의 회사 목록 갱신 시점에 DART 가 점검(800) 응답 → `DartAPIError` → 연합뉴스 알림까지 멈춘다.
- 수정 제안: 한 바퀴의 DART 쪽 실패는 경고 한 줄로 바꾸고 다음 폴링에 다시 시도한다(할당량 소진은 DART 폴링만 끄고 뉴스는 계속).

  ```python
  # before (cli.py:269-271)
  items = await watch_once(yna, dart if poll_dart else None, seen, codes, feeds)
  # after
  try:
      items = await watch_once(yna, dart if poll_dart else None, seen, codes, feeds)
  except DartQuotaExceededError as e:
      print(style.warn(f"DART 한도 소진 -- 공시 폴링을 멈춥니다: {e}"), file=sys.stderr)
      dart, items = None, []
  except (DartAPIError, httpx.HTTPError) as e:
      print(style.warn(f"이번 바퀴 DART 실패, 다음에 다시: {e}"), file=sys.stderr)
      items = []
  ```
  (`dart = None` 으로 바꾸면 `finally` 의 `close` 를 위해 원래 객체를 따로 들고 있어야 한다.)
- 확신도: CONFIRMED(경로 추적). 발생 빈도는 하루 1회 갱신 시점의 외부 상태에 달렸다.

### R4. Low — 네트워크 오류·CSV 경로 오류·끊긴 파이프가 트레이스백으로 끝난다

- 위치: cli.py:399-409 (잡는 예외 목록), cli.py:127
- 문제: `httpx.HTTPError`(연결 실패, 타임아웃, 재시도 소진한 5xx — base.py:133-154), `OSError`(CSV), `BrokenPipeError` 는 어떤 `except` 에도 걸리지 않는다. 모듈 문서가 약속한 "트레이스백 대신 한 줄"(cli.py:403 주석)이 이 경우에는 지켜지지 않는다. 키는 가려지므로 보안 문제는 아니다.
- 실패 시나리오: (a) Windows 에서 `krx-news dart -t 삼성전자 -d 365 --csv 삼성전자.csv` 를 다시 실행했는데 엑셀이 그 파일을 열어 두고 있음 → `PermissionError` 트레이스백(데이터는 이미 받아 놓고 버림). (b) `krx-news dart --json | head -3` → `BrokenPipeError` 트레이스백. (c) 회사망에서 `opendart.fss.or.kr` 차단 → `krx-news doc ...` 가 `httpx.ConnectError` 트레이스백.
- 수정 제안:

  ```python
  # after (cli.py:406 뒤에 추가)
  except httpx.HTTPError as e:
      print(f"krx-news: 네트워크 오류: {type(e).__name__}: {e}", file=sys.stderr)
      return 1
  except BrokenPipeError:
      os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
      return 141
  except OSError as e:
      print(f"krx-news: {e}", file=sys.stderr)
      return 1
  ```
- 확신도: CONFIRMED.

### R5. Low — `YonhapFeedError` 를 종료 코드 1 로 매핑한 절은 닿지 않는다

- 위치: cli.py:403, cli.py:406 (yonhap.py:53)
- 문제: `YonhapFeedError` 는 `ValueError` 하위라 앞 절(cli.py:403)이 먼저 잡아 2 를 돌려준다. 게다가 `news`·`watch` 는 관용 모드라 이 예외가 올라오지 않는다(yonhap.py:111-115). 읽는 사람은 "형식 이상 = 1"로 오해한다. R2 를 고쳐 `strict=True` 가 되면 실제로 2 가 나온다.
- 수정 제안: 의도가 1 이면 순서를 바꾼다.

  ```python
  # before
  except ValueError as e: ...return 2
  except (DartAPIError, DartQuotaExceededError, NaverAPIError, YonhapFeedError) as e: ...return 1
  # after
  except (DartAPIError, DartQuotaExceededError, NaverAPIError, YonhapFeedError) as e: ...return 1
  except ValueError as e: ...return 2
  ```
- 확신도: CONFIRMED.

### R6. Low — `--csv` 셀 값이 수식으로 해석될 수 있다(CSV formula injection)

- 위치: cli.py:130-133
- 문제: 제목·요약·회사명·URL 을 그대로 쓴다. 엑셀에서 바로 여는 것이 이 옵션의 목적(cli.py:126, cli.py:319)인데, `=`·`+`·`-`·`@`(그리고 탭·CR)로 시작하는 셀은 수식이 된다. 연합뉴스 요약·제목은 제3자 콘텐츠라 입력을 통제할 수 없다.
- 실패 시나리오: RSS 요약이 `- 코스피 2% 하락 ...` 처럼 하이픈으로 시작 → 엑셀이 수식으로 읽어 `#NAME?` 로 표시. 악의적 피드라면 `=HYPERLINK("http://...","클릭")` 같은 셀이 만들어진다. 지금 소스(연합뉴스·DART)를 보면 악용 가능성은 낮다.
- 수정 제안:

  ```python
  # before (cli.py:132)
  {k: " ".join(v) if isinstance(v, list) else v for k, v in row.items()}
  # after
  def _cell(v):
      v = " ".join(v) if isinstance(v, list) else v
      return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v
  {k: _cell(v) for k, v in row.items()}
  ```
- 확신도: CONFIRMED(무력화 처리가 없음). 실제 피해 가능성은 PLAUSIBLE·낮음.

### R7. Low — `news`·`watch` 의 `--limit` 0·음수가 검증 없이 이상하게 동작

- 위치: cli.py:162, cli.py:273, cli.py:313, cli.py:332
- 문제: `dart`·`search` 는 하위 계층이 `limit < 1` 을 `ValueError` 로 막지만(queries.py:102-103, naver.py:186-187), `news` 는 슬라이스만 하고 `watch` 는 `items[-args.limit:]` 를 쓴다.
- 실패 시나리오: `krx-news -n 0` → "조건에 맞는 기사가 지금 피드에 없습니다."(거짓 안내). `krx-news -n -1` → 마지막 기사 하나가 조용히 빠진다. `krx-news watch -n 0` → `items[-0:]` 가 전체라 "최근 0건"을 원했는데 백로그 전부가 찍힌다. `watch -n -2` → 앞 두 건만 빠진 거의 전부.
- 수정 제안:

  ```python
  # before (cli.py:313)
  p.add_argument("--limit", "-n", type=int, default=None, ...)
  # after: 0 이상만 받는 타입
  def _non_negative(text: str) -> int:
      n = int(text)
      if n < 0:
          raise argparse.ArgumentTypeError("must be 0 or more")
      return n
  # watch (cli.py:273)
  items = items[len(items) - args.limit:] if args.limit else []
  ```
- 확신도: CONFIRMED.

### R8. Low — 회사명 풀이와 `watch` 공시 폴링이 `DART_API_KEY` 만 보고 `_2`·`_3` 은 무시

- 위치: cli.py:148, cli.py:255
- 문제: `DartScraper.from_env()` 는 `DART_API_KEY`·`_2`·`_3` 중 하나만 있어도 된다(dart.py:33, dart.py:174-177). `krx-news dart`·`doc`·`doctor` 는 그 규칙을 따르는데, `_codes` 와 `watch` 는 `os.environ.get("DART_API_KEY")` 로 미리 걸러 다르게 동작한다.
- 실패 시나리오: `DART_API_KEY_2` 만 설정 → `krx-news doctor` 는 "DART 키 동작합니다 (키 1개)", `krx-news dart -t 삼성전자` 도 성공, 그런데 `krx-news news -t 삼성전자` 는 "company names need DART_API_KEY" 로 2, `krx-news watch -t 005930` 은 "(DART_API_KEY 를 넣으면 공시도)" 라며 공시를 빼 버린다.
- 수정 제안:

  ```python
  # before (cli.py:148)
  dart = DartScraper.from_env() if os.environ.get("DART_API_KEY") else None
  # after
  try:
      dart = DartScraper.from_env()
  except ValueError:
      dart = None
  ```
  cli.py:255-256 도 같은 방식으로.
- 확신도: CONFIRMED.

### R9. Low — 레거시 Windows 콘솔에서 색 코드가 글자로 보일 수 있다

- 위치: cli.py:72, cli.py:75
- 문제: `isatty()` 만 보고 ANSI 이스케이프를 쓴다. Windows Terminal 은 VT 를 처리하지만, conhost 기반 cmd.exe·Windows PowerShell 창은 프로세스가 `ENABLE_VIRTUAL_TERMINAL_PROCESSING` 을 켜지 않으면 `←[2m11-26 19:49←[0m` 처럼 찍힌다. Python 은 이 모드를 스스로 켜지 않는다.
- 수정 제안:

  ```python
  # after (_Style.__init__ 에)
  if self.on and sys.platform == "win32":
      self.on = _enable_vt(stream)   # ctypes 로 GetConsoleMode/SetConsoleMode, 실패하면 False
  ```
- 확신도: PLAUSIBLE(콘솔 종류에 달림).

### R10. Low — 한국어 Windows 에서 `--json` 을 파일·파이프로 돌리면 cp949 바이트가 되고 일부 글자는 `?` 로 바뀐다

- 위치: cli.py:121, cli.py:387
- 문제: 리디렉션된 stdout 의 인코딩은 로캘(cp949)이다. `ensure_ascii=False` 라 결과 파일은 UTF-8 이 아닌 cp949 JSON 이고, `_tolerate_unencodable` 때문에 cp949 밖 글자(이모지, 일부 한자·기호)는 오류 없이 `?` 로 바뀐다. JSON 은 상호 운용 시 UTF-8 이어야 한다(RFC 8259).
- 실패 시나리오: `krx-news dart --json > a.json` 후 `jq . a.json` 또는 `json.load(open("a.json", encoding="utf-8"))` → 디코딩 오류. 제목의 cp949 밖 글자는 `?` 로 손실.
- 수정 제안:

  ```python
  # after (_emit_json 앞, out 이 sys.stdout 일 때만)
  if out is sys.stdout and not out.isatty() and hasattr(out, "reconfigure"):
      out.reconfigure(encoding="utf-8")
  ```
- 확신도: PLAUSIBLE(`PYTHONUTF8`·`PYTHONIOENCODING` 설정과 로캘에 달림).

### R11. Nit — "키 없음"의 종료 코드가 명령마다 다르다

- 위치: cli.py:141(→1), cli.py:403-405(→2)
- 문제: `dart`·`doc` 의 DART 키 없음은 `SystemExit` 문자열이라 1, `news -t 삼성전자` 의 DART 키 없음과 `search` 의 네이버 키 없음은 `ValueError` 라 2. `watch` 간격 하한 위반도 사용법 오류인데 1 이다(cli.py:247).
- 수정 제안: `_dart_from_env` 가 `ValueError(_dart_key_help())` 를 올리게 해 `main` 한 곳에서 2 로 매핑하거나, 문서(README·`--help`)에 코드 의미를 적는다.
- 확신도: CONFIRMED.

### R12. Nit — `-t` 의 `nargs="+"` 가 뒤따르는 위치 인자를 삼킨다

- 위치: cli.py:308
- 문제: `krx-news search -t 005930 삼성전자` → `삼성전자` 가 종목으로 들어가 "the following arguments are required: query"(2). `krx-news -t 005930 dart` → `news -t 005930 dart` 로 바뀌어 `dart` 를 회사명으로 풀려 한다. argparse 의 흔한 함정이다.
- 수정 제안: 도움말·README 에 "위치 인자를 먼저" 를 적거나 `action="extend", nargs="+"` 와 함께 예시를 `search 삼성전자 -t 005930` 순서로 둔다.
- 확신도: CONFIRMED.

### R13. Nit — `search` 는 0건일 때 안내 문구가 없다

- 위치: cli.py:217-221
- 문제: `news`·`dart` 와 달리 결과가 없으면 출처 줄만 찍힌다.
- 수정 제안: `if not articles: print(style.dim("검색 결과가 없습니다."), file=out)`.
- 확신도: CONFIRMED.

### R14. Nit — `krx-news mcp` 경로는 Ctrl+C 처리가 없다

- 위치: cli.py:397-398 (`asyncio.run` 의 `try` 밖)
- 문제: 터미널에서 `krx-news mcp` 를 직접 띄우고 Ctrl+C 를 누르면 `KeyboardInterrupt` 트레이스백이 나온다(MCP 클라이언트가 띄울 때는 보통 stdin 종료나 시그널로 끝나 문제가 덜하다).
- 수정 제안: `try: return _cmd_mcp(args, out) except KeyboardInterrupt: return 130`.
- 확신도: PLAUSIBLE(SDK 의 `run("stdio")` 가 `KeyboardInterrupt` 를 어떻게 다루는지에 달림).

### 점검했고 문제없던 것

- 키 노출: 오류 한 줄, 트레이스백, 로그 어디에도 키 값이 나오지 않는다(6절).
- Ctrl+C: `watch` 는 취소 → `finally`/`__aexit__` 정리 → 130 으로 끝난다. 관용 `except Exception` 들이 `CancelledError` 를 삼키지 않는다(4절 `_cmd_watch`).
- cp949 콘솔: `_tolerate_unencodable` 가 `out` 미지정일 때 stdout·stderr 모두 `errors="replace"` 로 바꾼다(cli.py:386-388), 테스트로 확인된다(test_doctor.py:129-143).
- CSV 인코딩: `utf-8-sig` + `newline=""` 조합이 맞다. 헤더 순서가 `disclosure_row` 와 같다.
- `--csv` 기본 전부 / 화면·JSON 기본 제한: cli.py:395-396 이 `csv` 가 있으면 기본값을 넣지 않는다(test_frame.py:120-132).
- `--json`·`--csv` 상호 배타와 `search` 에 `--csv` 가 없는 것: 의도대로(설계 결정, 보고 대상 아님).
- `watch` 간격 하한: 의도된 거절(설계 결정).
- `SystemExit` 는 리소스를 만들기 전에만 난다(cli.py:141, 247, 249).
- `_disclosure_line` 의 `ljust` 를 색 입히기 전에 적용해 열이 맞는다.
- `NO_COLOR` 가 빈 문자열이면 색을 유지하는 것은 no-color.org 규칙과 같다.
- `watch` 의 DART 스크레이퍼는 `try` 밖(cli.py:256)에서 만들어지지만 HTTP 클라이언트는 첫 요청 때 생기므로(base.py:82-102) 그 사이 예외가 나도 새는 연결이 없다.

## 8. 테스트 커버리지

| 테스트 | 덮는 동작 |
|---|---|
| tests/test_cli_mcp.py::test_cli_without_arguments_prints_yonhap_market | 인자 없음 → `news`, 화면 출력, 출처 줄, `market.xml` 요청 (cli.py:392-393, 169-174) |
| tests/test_cli_mcp.py::test_cli_news_ticker_filter_and_json | `-t` 코드 필터, `--json` 형태 (cli.py:157-165) |
| tests/test_cli_mcp.py::test_cli_dart_json | `dart --keyword --json`, `disclosure_row` 키 전체 (cli.py:189-191) |
| tests/test_cli_mcp.py::test_cli_dart_collapses_title_whitespace | 화면 줄의 공백 접기, `--corrections` (cli.py:101) |
| tests/test_cli_mcp.py::test_cli_doc | `doc` 정상 출력 (cli.py:203-207) |
| tests/test_cli_mcp.py::test_cli_dart_without_key_explains | DART 키 없음 → `SystemExit` 안내 (cli.py:137-141) |
| tests/test_cli_mcp.py::test_cli_bad_ticker_is_one_line_error | `ValueError` → 2, stderr 한 줄 (cli.py:403-405) |
| tests/test_cli_mcp.py::test_cli_dart_api_error_is_one_line | `DartAPIError` → 1 (cli.py:406-409) |
| tests/test_cli_mcp.py::test_cli_watch_once_shows_news_and_disclosures | `watch --once`, 뉴스+공시, 정정 제외 (cli.py:245-283) |
| tests/test_cli_mcp.py::test_cli_watch_refuses_aggressive_polling | 간격 하한 두 가지 (cli.py:246-251) |
| tests/test_cli_mcp.py::test_watch_once_only_returns_new_items | `watch_once` 중복 제거 (cli.py:225-242) |
| tests/test_cli_mcp.py::test_readme_cli_commands_parse | README 의 모든 `krx-news ...`·`uvx krx-news-client ...` 예시가 `build_parser` 로 해석됨 |
| tests/test_cli_mcp.py::test_server_json_matches_package | 레지스트리 실행 인자가 `krx-news-client mcp` (→ `_cmd_mcp`) |
| tests/test_frame.py::test_cli_news_csv_opens_in_excel | `news --csv` BOM·열·`tickers` 펼침·저장 안내 (cli.py:125-134) |
| tests/test_frame.py::test_cli_dart_csv | `dart -t 회사명 --csv` |
| tests/test_frame.py::test_cli_json_and_csv_together_is_an_error | 상호 배타 그룹 (cli.py:315) |
| tests/test_frame.py::test_cli_search_has_no_csv | `search` 에 `--csv` 없음 (cli.py:355) |
| tests/test_frame.py::test_cli_csv_saves_everything_unless_limit_given | `--csv` 기본 전부, `-n` 존중, JSON 은 기본 제한 (cli.py:395-396) |
| tests/test_companies.py::test_cli_dart_by_name | `dart -t 삼성전자 --json` 회사명 풀이 |
| tests/test_companies.py::test_cli_news_name_without_key_explains | 회사명 + 키 없음 → 2 (cli.py:148, queries.py:63-64) |
| tests/test_doctor.py::test_cli_doctor_subcommand | `doctor` 하위 명령 연결 (cli.py:368) |
| tests/test_doctor.py::test_cli_survives_a_cp949_stdout | `_tolerate_unencodable` (cli.py:372-388) |

테스트가 없는 분기(넣을 가치가 있는 것):

- `search` 실행 경로 전체(cli.py:210-222): 키 없음 → 2, 401 → 1(`NaverAPIError`), `--json`, 출처 줄. 지금은 파서 해석만 검사된다.
- `KeyboardInterrupt` → 130(cli.py:401-402)과 `watch` 의 취소 시 `dart.close()` 호출(cli.py:285-287). `watch_once` 를 목으로 바꿔 `KeyboardInterrupt` 를 올리면 된다.
- `DartQuotaExceededError` → 1.
- `watch` 의 두 번째 바퀴 이후(`--once` 없이 `asyncio.sleep` 을 목으로 바꿔 두 바퀴), `--backlog`, `-n` 으로 첫 바퀴 자르기, DART 폴링 간격 판정(cli.py:266).
- `_Style` 색 켜짐 경로(`isatty()` 가 True 인 가짜 스트림)와 `NO_COLOR`.
- `--version` 출력과 `_version` 의 `PackageNotFoundError` 분기.
- `_cmd_mcp`(mcp 미설치 시 안내 포함).
- R1·R2 를 고친다면: DART 010 응답에 `krx-news dart` 가 0 이 아닌 코드를 내는지, 연합뉴스 503 에 `krx-news` 가 0 이 아닌 코드를 내는지.
- R7 을 고친다면: `watch -n 0 --once` 가 아무것도 찍지 않는지.
