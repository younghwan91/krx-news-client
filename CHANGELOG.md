# 변경 이력

이 프로젝트는 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/) 형식을 따르며,
[유의적 버전](https://semver.org/lang/ko/)을 사용합니다.

## [Unreleased]

### Changed

- **공시 원문 텍스트를 약 9배 빨리 뽑는다.** `fetch_document`·`read_disclosure`·MCP 원문 조회가 BeautifulSoup
  트리를 만들지 않고 lxml 파서가 주는 글만 모은다(5.7MB 문서 약 2.1초 → 0.23초). `text` 는 예전과 한 글자도
  같다(예전 구현과 견주는 테스트로 고정). `krx-news` 를 띄울 때 bs4 를 불러오지 않아 시작이 약 35ms 빨라졌다.
- **`beautifulsoup4` 를 런타임 의존성에서 뺐다.** 위 변경 뒤로 코드가 쓰지 않는다. 설치 크기가 줄고, 테스트용 `dev`
  extra 에만 남는다. bs4 를 이 패키지에 기대어 import 하던 코드는 직접 설치해야 한다.
- **`search_disclosures_range(corp_cls=[])` 는 `ValueError` 다.** 지금까지는 요청 없이 빈 목록을 돌려줘 백필이 그
  기간을 "공시 없음"으로 적재할 수 있었다. 전체 시장은 `None` 이다.
- **토스 응답 모양이 바뀌면 조용히 넘기지 않는다.** `scrape_news(strict=True)` 는 `result.news` 가 없으면,
  `fetch_article_detail` 은 발행 시각을 읽을 수 없으면 `TossResponseError` 를 올린다. 예전에는 각각 0건과
  지금 시각을 돌려줬다.
- **`NewsArticle`·`Disclosure` 가 시간대 없는 시각을 받지 않는다.** `published_at`·`collected_at` 에 naive 값을 넣으면
  pydantic `ValidationError` 다. KST 인지 UTC 인지 알 수 없어 9시간 밀린 시각이 조용히 섞이던 길을 막는다. 시간대가
  있는 값은 같은 순간의 KST 로 바꾼다. 직접 모델을 만드는 코드는 `tzinfo=KST` 를 붙인다.
- **`Deduplicator` 는 `max_size` 보다 큰 묶음이 오면 그 묶음까지 기억한다.** 지금까지는 넘친 항목이 폴링마다 새것으로
  나왔다.
- **종목코드를 읽는 규칙이 하나가 됐다.** `a005930` 은 어디서나 `005930` 이고(DART 조회는 회사명으로 오해했다),
  토스 종목별 뉴스와 `queries.stock_code` 는 `SIMPAC` 처럼 숫자로 시작하지 않는 6글자를 `ValueError` 로 거절한다.

### Fixed

- **DART 요청을 겹쳐 보내도 키를 건너뛰지 않는다.** `asyncio.gather` 로 부르면 요청끼리 키 순서를 밀어, 살아 있는
  키가 있어도 `DartQuotaExceededError` 가 날 수 있었다. 이제 요청마다 모든 키를 한 번씩 써 본다.
- **MCP 가 모르는 인자를 거절한다.** `ticker` 를 `tickers` 로 잘못 적으면 조용히 버려져, 전체 시장 공시가 그 종목의
  것처럼 돌아갔다.
- **MCP `recent_disclosures` 가 결과의 한계를 말해 준다.** 0건이면 그 사실과 정정 공시를 뺐다는 것을, `limit` 에서
  잘렸으면 더 있다는 것을 글로 알린다. `limit` 은 200, `read_disclosure` 의 `max_chars` 는 10만 자가 상한이다.
- **오류가 다음에 할 일을 알려 준다.** `-t 005930,000660` 처럼 쉼표로 이은 코드, 등록되지 않은 DART 키(010), 아직 원문이
  없는 공시(014).
- **README 명령을 zsh 와 Windows cmd 에 그대로 붙여 넣을 수 있다.** 줄 끝 `#` 설명과 작은따옴표를 없앴다.
- **한도가 찬 DART 키를 요청마다 먼저 써 보지 않는다.** 마지막 응답이 한도 초과였던 키는 순서를 뒤로 미룬다. 키 3개 중
  하나가 찬 채 300페이지를 받으면 400번 요청하던 것이 301번이 된다.
- **회사 목록을 겹쳐 받지 않는다.** MCP 도구가 동시에 불리면 호출마다 3.6MB 목록을 따로 받았다.
- **`asyncio.gather` 로 겹친 요청에도 요청 간 대기(`min_delay`)가 지켜진다.** 지금까지는 한꺼번에 나갔다.
- **`krx-news doctor` 는 소스마다 한 번만 시도한다.** 방화벽에 막힌 곳에서 재시도 때문에 1분 넘게 걸렸다.
- **`search_disclosures_all`·`_range`·`scrape_disclosures` 가 접수번호마다 한 건만 준다.** 페이지를 넘기는 사이 새
  공시가 접수되면 같은 공시가 두 번 나왔다. `recent_disclosures` 에는 이미 있던 처리다.
- **`krx-news watch` 의 첫 폴링이 실패해도 밀린 기사·공시를 "새 것"으로 쏟아내지 않는다.** 섹션마다, 그리고 DART
  를 따로 세어 처음 성공한 바퀴에서 `--limit` 만큼만 보인다. DART 목록 조회 오류도 이제 stderr 에 한 줄 알린다. 이때 그
  바퀴에서 받다 만 공시는 보이지 않고, 다음 주기에 처음부터 다시 받는다.
- **토스 대시보드 항목 하나의 `null` 값 때문에 피드 전체를 버리지 않는다.**
- **공시 키워드가 화면에 보이는 제목과 맞는다.** DART 제목의 긴 공백 때문에, 출력에서 복사한 제목으로 찾으면 0건이었다.
- **네이버 `scrape_news("삼성전자")` 가 글자마다 따로 검색하지 않는다.** 소문자 `a005930` 도 `005930` 으로 붙인다.
- **실패를 "결과 없음"으로 보이지 않는다.** 연합뉴스·네이버 응답에 항목이 있는데 하나도 읽지 못하면(날짜 형식 변경
  등) `YonhapFeedError`·`NaverAPIError` 를 올린다. `krx-news watch --once` 는 켜 둔 소스가 모두 실패하면 1 로
  끝난다. 네이버가 JSON 이 아닌 점검 화면을 주면 "잘못된 인자"(2)가 아니라 `NaverAPIError`(1)다. 상장사가 하나도
  없는 회사 목록은 오류로 보고 하루 캐시하지 않는다.
- **`DART_API_KEY_2`·`_3` 만 있어도 `news -t 회사명`·`watch` 공시가 동작한다.** 공백뿐인 키는 없는 것으로 본다.
- **타임아웃 오류에 이유가 나온다.** 지금까지는 `krx-news: ` 뒤가 비어 있었다.
- **출력 실패에 트레이스백이 나오지 않는다.** `krx-news | head` 는 조용히 끝나고, 쓸 수 없는 `--csv` 경로는 한 줄
  오류(종료 코드 1)다.
- **`get_news(limit=0)`·`news -n -1`·`get_news([])` 는 `ValueError` 다.** 음수는 오래된 기사를 조용히 버렸다.
- **`krx-news doctor` 가 네이버 키 둘 중 하나만 있으면 빠진 변수 이름을 알린다.**
- **`to_dataframe` 의 시각 열이 언제나 KST datetime 이다.** JSON 에서 되읽은 항목이 섞이거나 결과가 0건이면 `object`
  열이 돼 `.dt` 가 실패했다.
- **`examples/stock_alert.py` 가 한 기사에 맞는 종목을 모두 알린다.** 첫 종목만 알리고 나머지는 버렸다.

### Security

- **네이버 Client Secret 이 로그에 남을 수 있던 경우를 막았다.** 줄바꿈이 붙은 값을 `NaverNewsScraper(...)` 에 직접
  넣으면 HTTP 라이브러리의 오류 메시지에 값이 실렸다. 앞뒤 공백은 자르고, 보낼 수 없는 글자가 남으면 값 없이
  `ValueError` 를 낸다. 네이버가 다른 주소로 돌려보내도 키를 들고 따라가지 않는다.
- **터미널 출력에서 제어 문자를 뺀다.** 공시·기사 글에 섞인 ESC 가 화면을 지우거나 줄을 가릴 수 있었다. 모델과
  `--json` 은 원문 그대로다.
- **PyPI 배포 워크플로가 태그·버전 일치, main 포함 여부, 테스트를 먼저 확인한다.** 업로드 권한은 빌드와 분리한
  잡에만 있고 액션은 커밋 SHA 로 고정했다.

## [0.7.0] - 2026-12-07

### Added

- **`await` 없이 부르는 동기 함수.** `get_news()`(연합뉴스, 키 없음)·`get_disclosures()`(최근 0~7일 DART)·
  `read_disclosure()`(공시 원문)·`search_news()`(네이버). 스크립트에서는 `asyncio.run`으로, 이미 루프가 도는
  Jupyter에서는 별도 스레드의 새 루프에서 돈다. `get_news`는 피드를 못 읽으면 빈 리스트 대신 예외를 올린다.
  README 빠른 시작이 `async with` 없이 세 줄이 됐다. 2026-12-06 실제 연합뉴스 RSS·DART로 확인했다.

- **종목명으로 찾기.** `get_disclosures(["삼성전자"])`, `krx-news dart -t 현대자동차`, MCP
  `recent_disclosures(ticker="삼성전자")`처럼 종목코드 자리에 DART 회사명을 쓴다. `find_company()`·
  `CompanyDirectory`·`Company`·`DartScraper.fetch_companies()`(DART 고유번호 목록 `corpCode.xml`, 상장사만)를
  더했다. 목록(zip 3.6MB)은 프로세스 메모리에 하루 두고 디스크에는 쓰지 않는다. 이름은 DART 정식 이름과
  같아야 하고(띄어쓰기·영문 대소문자 무시), 못 찾으면 가까운 이름을 담은 `ValueError`("현대차" → 현대차증권
  (001500), 현대자동차(005380)). 같은 이름이 둘이면(옛 법인과 합병 뒤 법인, 예: 삼성물산 000830·028260)
  DART 변경일이 최근인 곳을 고르고, 변경일까지 같으면 오류를 낸다. 6자리 영숫자 이름(SIMPAC 등)은 숫자로
  시작하지 않아 코드로 오인하지 않는다.
- **종목을 주면 회사별로 검색한다.** 종목이 10개 이하면 `list.json`을 `corp_code`로 불러 회사마다 보통
  한 번 호출로 끝나고, DART의 3개월 기간 제한이 없어 `days`를 최대 3660(약 10년)까지 받는다. 전 종목이거나
  11개 이상이면 지금처럼 전체 시장을 받아 거르고 최대 7일이다. `search_disclosures`·`scrape_disclosures`에
  `corp_code` 인자를 더했다. 2026-12-06 실제 DART로 확인했다(삼성전자 2016~2026 구간 `000`, 5,621건).
- **`to_dataframe()`와 `krx-news-client[pandas]`.** 뉴스·공시·회사 목록을 pandas DataFrame으로 바꾼다.
  시각 열은 KST tz를 그대로 가지고, 읽기 쉬운 열(`published_at`·`source`·`company`·`ticker`·`title`·`url`)이
  앞에 온다. pandas는 선택 설치이고, 없으면 설치 방법을 담은 `ImportError`를 낸다.
- **예제 `examples/filings_to_csv.py`.** `python examples/filings_to_csv.py 삼성전자 [--days 365]`가 그 회사의
  공시를 `get_disclosures` + `to_dataframe`으로 받아 `삼성전자_공시.csv`(`utf-8-sig`, 엑셀에서 한글이 깨지지
  않음)로 저장하고, 제목에 자주 나온 말 상위 5개와 건수를 찍는다. 키가 없으면 `krx-news doctor`를 안내하고
  끝낸다. 2026-12-07 실제 DART로 삼성전자 365일치 2,865건을 저장해 확인했다.
- **CLI `--csv FILE`.** `news`·`dart` 결과를 엑셀에서 바로 열리는 UTF-8 BOM CSV로 저장한다. `search`에는
  넣지 않았다 -- 네이버 검색 API 약관이 결과 저장을 금한다.
- **`krx-news dart --since YYYY-MM-DD`.** 며칠인지 세는 대신 날짜로 기간을 준다(`--since 2026-01-01`).
  오늘(KST)까지의 날짜 수로 바꿔 `recent_disclosures(days=...)`에 넘기므로 기간 제한(전 종목 7일, 종목을 주면
  3660일)은 `-d`와 같다. `-d`와 같이 주면 argparse 오류, 형식이 틀리거나 미래 날짜면 트레이스백 없이 한 줄
  오류(종료 코드 2)다. 아무것도 주지 않을 때의 기본(`-d 1`, 어제·오늘)은 그대로다.
- **`krx-news doctor`.** 연합뉴스 RSS 접속, DART 키(오늘 날짜로 한 번 호출), 네이버 키(설정했을 때만 한 번
  호출), pandas·mcp 설치를 한 화면에 보여 준다. 키 값은 찍지 않는다. 빠진 키는 발급처와 OS에 맞는 설정
  명령(Windows는 PowerShell `$env:`·`setx`, 그 밖은 `export`)을 보여 준다. 켜 둔 것이 동작하지 않을 때만
  종료 코드 1이다(키 없음은 선택). CLI의 "키 없음" 오류도 같은 OS별 안내를 쓴다.
- **README에 Claude Desktop·Cursor·VS Code용 MCP 설정.** 지금까지는 Claude Code 명령 한 줄뿐이었다. 접히는
  블록에 클라이언트별 JSON과 설정 파일 위치를 넣었다. VS Code 예시는 키를 `promptString` 입력으로 받아 파일에
  남기지 않는다. JSON이 깨지거나 명령이 패키지 진입점과 어긋나면 테스트가 실패한다. 2026-12-07 README 명령
  그대로 PyPI 0.6.1 서버에 stdio로 붙어 도구 목록을 받았다.
- **`krx-news watch --json`.** 새 기사·공시를 한 줄에 JSON 하나(JSON Lines)로 찍는다. 줄마다 `"kind"`가
  `"news"` 또는 `"disclosure"`이고, 나머지 필드는 `news --json`·`dart --json`과 같다. 시작할 때의 제목 줄은
  찍지 않아 `jq`·봇이 첫 줄부터 읽는다. `--json`을 주지 않으면 출력은 그대로다.
- **DART 공시 제목 용어집 `docs/glossary.md`·`docs/glossary.en.md`.** `keyword`·`-k`에 넣을 제목 키워드 46개를
  영어 뜻·한 줄 설명·실제 제목 예와 함께 정리하고, 정정·첨부 표시와 기본으로 빼는 이유를 적었다. 키워드와 예시
  제목은 모두 2026-11-30~12-07 전 종목 DART 공시 4,340건에서 실제로 확인했다. DART 제목의 가운뎃점이
  `ㆍ`(U+318D)라 `·`로 치면 맞지 않는다는 점도 적었다. 한·영 표가 갈라지거나, 키워드가 예시 제목에 없거나,
  `CORRECTION_MARKERS`가 문서와 달라지면 테스트가 실패한다.
- **`krx_news_client.settings`와 `models/payloads.py`.** 환경변수 이름(`DART_API_KEY`·`_2`·`_3`,
  `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`, `NO_COLOR`)과 코드에 흩어져 있던 기본값(HTTP 타임아웃·재시도·대기,
  조회 기간 상한, `watch` 간격, 회사 목록 캐시, `Deduplicator` 크기)을 frozen dataclass 한 곳에 모았다.
  `Settings.from_env()`는 부를 때마다 환경을 읽고 repr 에 키 값을 싣지 않는다. DART `list.json` 원본과
  공시 출력 행은 TypedDict(`DartListItem`·`DartListResponse`·`DisclosureRow`)로 모양을 적었고,
  `queries.to_disclosure_row()`가 `DisclosureRow`를 돌려준다. 이름·기본값·반환 모양은 그대로이고, 옛 상수
  (`queries.MAX_DAYS`·`companies.CACHE_SECONDS`·`dart.DEFAULT_KEY_ENV` 등)는 별칭으로 남겼다.

### Changed

- **회사 목록·공시 원문 파싱이 이벤트 루프를 막지 않는다(#59).** `corpCode.xml`(풀면 약 30MB)을 통째로 메모리에
  올려 트리를 만들던 것을 zip 안 파일에서 바로 `iterparse` 로 한 요소씩 읽고 비우게 바꿨다. 이 파싱과 공시 원문
  파싱은 `asyncio.to_thread` 로 루프 밖에서 돌아, MCP 서버처럼 오래 도는 프로세스에서 다른 요청이 멈추지 않는다.
  원문 zip 은 풀었을 때 크기 합계가 50MB(`MAX_DOCUMENT_BYTES`)를 넘으면 `DartAPIError` 다. XML 안전 설정
  (`resolve_entities=False`, `no_network=True`)은 그대로다.
- **공시 조회가 `limit` 을 채우면 남은 페이지를 받지 않는다(#58).** `get_disclosures`·`krx-news dart`·MCP
  `recent_disclosures` 가 `limit` 건만 돌려주면서도 기간의 `list.json` 을 마지막 페이지까지 받아, 전 종목 하루치에
  10~30번, MCP `days=7` 이면 35~100번을 불렀다. DART 는 접수일 내림차순으로 준다(2026-12-07 실제 요청으로 확인:
  2일치 13쪽에서 페이지를 넘겨도 날짜가 거꾸로 가지 않았다). 다만 같은 날 안에서는 접수번호 순서가 아니어서,
  `limit` 번째 공시의 접수일이 끝난 페이지까지 받고 멈춘다 -- 결과는 전부 받을 때와 같다.
  `DartScraper.scrape_disclosures(stop_when=...)` 로 같은 멈춤 조건을 직접 줄 수 있다. `watch`(오늘치 전부,
  `limit` 없음)는 그대로다 -- 같은 날 안의 순서를 믿을 수 없어 "한 페이지가 모두 본 것"으로 멈추면 새 공시를
  놓칠 수 있다.
- **모든 함수·클래스에 타입 힌트와 Google 스타일 docstring.** `Args`·`Returns`·`Raises` 를 갖춰 IDE 와
  `help()` 에서 바로 읽힌다. `async with DartScraper(...) as dart` 의 `dart` 가 이제 `Any` 가 아니라 그
  스크레이퍼 타입으로 잡힌다(`__aenter__ -> Self`). 동작은 바뀌지 않는다. 쓰지 않던 `naver` 모듈 로거를 지웠다.
- **README 첫 그림을 지금 받을 수 있는 데이터로 다시 그렸다.** 예전 그림은 차단된 토스 뉴스 499건이 주인공이었다.
  새 그림은 회사명으로 부른 다섯 회사의 90일치 DART 공시와, 그중 한 건을 `read_disclosure`로 읽은 원문
  항목이다. 연합뉴스(재배포·AI 이용 금지)와 네이버(제3자 제공 금지)는 공개 그림에 쓸 수 없어 넣지 않았다.
  소셜 미리보기 카드도 README 문구에 맞춰 다시 만들었다.
- **가이드에 동기 함수·DataFrame, 회사명 찾기, 연합뉴스, 네이버 절을 더하고 토스를 뒤로 옮겼다.** 구조 그림도
  지금 모듈(동기 함수·회사명 풀이·네 소스·CLI·MCP)에 맞췄다. 예제는 2026-12-06 실제 DART로 돌려 확인했다.
- `DartScraper.from_env()`가 키가 없을 때 내는 `ValueError`에 발급처(opendart.fss.or.kr)를 적는다.

### Fixed

- **작은 경계 문제 묶음(#61).**
  - 소문자 종목코드(`0193k0`)를 대문자로 맞춘다(`check_ticker`·`stock_code`·네이버 `tickers`). 연합뉴스는
    `[0193K0]` 로 적어 소문자로는 걸리지 않았다.
  - 시각을 수집 시각으로 채우지 않는다. 토스 대시보드 항목은 `createdAt` 을 못 읽으면 버리고(종목별 경로와 같다),
    DART 는 `rcept_dt` 를 못 읽으면 접수번호 앞 8자리(접수일)를 쓴다.
  - DART `corp_name`·`stock_code` 가 JSON `null` 이면 빈 문자열로 둔다(관용 경로가 검증 오류로 멈추지 않게).
  - `disclosure_row` 의 `date` 를 KST 날짜로 뽑는다(UTC 로 읽어 온 값이면 하루 앞 날짜가 나왔다).
  - `watch` 첫 화면은 기사·공시를 따로 최근 `--limit` 건씩 보여 준다. 공시는 00:00 KST 라 합쳐 자르면 늘 잘렸고,
    잘린 공시는 다시 나오지 않았다. `--limit 0` 은 새로 뜬 것만(예전에는 전부), 음수는 오류다.
  - 네이버 `search_news` 가 문서대로 1,099건까지 닿는다. 마지막 페이지를 `start=1000` 으로 당겨 받는다(예전에는
    `start` 가 1001 에서 멈춰 1,000건).
- **전 종목 공시 경로에 접수번호 중복 제거가 없던 문제(#60).** 종목을 10개까지 주는 회사별 경로만 `rcept_no` 로
  중복을 걷어냈다. `list.json` 을 넘기는 사이 새 공시가 접수되면 앞 페이지 끝의 공시가 다음 페이지로 밀려
  결과에 두 번 들어갔다(백테스트 입력에 이벤트가 하나 더 생긴다). 이제 두 경로 모두 접수번호마다 한 건이다.
- **`doctor` 가 예비 DART 키를 확인하지 않던 문제(#57).** `DART_API_KEY_2`·`_3` 을 넣어도 첫 키로 한 번만 요청하고
  "동작합니다 (키 2개)"라고 찍었다. 실제 호출은 키를 번갈아 써서 예비 키 오타는 두 번에 한 번 `010` 이 났다. 이제 키마다
  따로 요청해 "DART 키 1"·"DART 키 2" 줄로 보이고(키 값은 찍지 않는다), 실패하면 고칠 환경변수 이름을 알려 주며
  종료 코드 1 이다. 키가 하나면 출력은 예전과 같다.
- **`quarter_ranges` 가 역순 기간에 조용히 0건이던 문제(#56).** `search_disclosures_range(bgn_de="20261231",
  end_de="20260101")` 처럼 시작일이 종료일보다 늦으면 요청 없이 `[]` 를 돌려줘 백필이 그 기간을 "공시 없음"으로
  적재했다. 이제 요청 전에 `ValueError("start … is after end …")` 를 낸다. 같은 날은 지금처럼 구간 하나다.
- **DART 점검 페이지·깨진 zip 이 엉뚱한 예외로 나오던 문제(#55).** `list.json` 이 JSON 대신 점검 안내 HTML 을
  주면 `JSONDecodeError`(= `ValueError`)가 나서 CLI 는 "잘못된 인자"처럼 종료 코드 2, MCP 는 인자를 고치라는
  신호를 줬다. 잘린 zip 은 `BadZipFile`, 빈 회사 목록 zip 은 `IndexError` 트레이스백이었다. 이제 모두
  `DartAPIError`(content-type·"broken"·"empty" 를 담은 메시지, 키 값 없음)이고 CLI 종료 코드는 1 이다. 관용 경로
  (`scrape_disclosures` 기본값)는 지금처럼 로그를 남기고 넘어간다.
- **`--csv` 수식 주입(#54).** 셀이 `=`·`+`·`-`·`@`·탭·CR 로 시작하면 그대로 써서 엑셀이 수식으로 실행했다
  (기사 제목·요약은 제3자 콘텐츠다. "-3% 급락" 같은 제목은 `#NAME?` 으로 보였다). 이제 그런 문자열 앞에 `'` 를
  붙인다(OWASP CSV Injection 권고). bool·숫자·빈 값과 `--json` 출력은 그대로다.
- **`watch` 가 DART 오류 한 번에 멈추던 문제(#52).** 회사 목록(`corpCode.xml`) 조회 실패·DART 점검·HTTP 오류·
  하루 한도 초과가 트레이스백으로 명령 전체를 끝내 키 없이도 되는 연합뉴스 폴링까지 멈췄다. 이제 stderr 에 한 줄
  알리고 다음 `--dart-interval` 에 다시 시도한다. 한도 초과면 그 KST 날짜 동안 공시를 쉬고 뉴스만 계속한다.
  `watch_once(..., dart_errors=[])` 로 오류를 받아 볼 수 있다(주지 않으면 지금처럼 올린다).
- **`tickers` 에 문자열 하나를 넘기면 글자 단위로 쪼개지던 문제(#53).** `get_news(tickers="005930")` 는 조용히
  0건, `get_disclosures("005930")` 은 `'0'` 에 대한 엉뚱한 `ValueError`, `search_news(..., tickers="005930")` 는
  기사마다 `tickers=['0','0','5','9','3','0']` 이었다. 이제 문자열 하나는 `[값]` 으로 받는다(`ticker_list`).
  `get_news` 는 `A101000` 을 `101000` 으로 맞추고, 회사명·5자리 숫자처럼 기사에 걸릴 수 없는 값은 요청 전에
  `ValueError` 로 막는다. `NaverNewsScraper.search_news` 도 6자리 코드가 아닌 `tickers` 를 거부한다.
- **Windows 에서 import 가 실패하던 문제.** `KST = ZoneInfo("Asia/Seoul")` 는 Windows 에서 `tzdata` 패키지가
  있어야 하는데 의존성에 없었다(선택 설치 pandas 만 끌어왔다). pandas 없이 설치하면 `import krx_news_client`·
  `uvx krx-news-client`·MCP 서버가 `ZoneInfoNotFoundError` 로 멈췄다. Windows 에서만 `tzdata` 를 설치하게
  하고, CI 에 Windows 기본 설치 import 확인을 더했다.
- **DART 오류를 "공시 없음"으로 돌려주지 않는다.** `get_disclosures()`·`krx-news dart`·MCP
  `recent_disclosures` 가 폴링용 관용 경로를 타서, 키 오류(`010`)·DART 점검·503 이 빈 목록이 됐다(CLI 는
  "조건에 맞는 공시가 없습니다"와 종료 코드 0, MCP 는 모델에게 `[]`). 이제 오류를 그대로 올린다(CLI 종료 코드
  1, MCP 는 오류 메시지). `scrape_disclosures(strict=True)` 와 `queries.recent_disclosures(strict=...)` 를
  더했다. `scrape_disclosures` 의 기본값과 `krx-news watch` 폴링은 그대로 관용이다.
- **`krx-news news` 가 피드 장애를 "기사 없음"으로 보이지 않는다.** 연합뉴스 503·형식 오류면 종료 코드 1 과
  한 줄 오류를 낸다(`get_news()` 와 같다). 재시도 뒤에도 실패한 HTTP 오류는 트레이스백 대신 한 줄로,
  `YonhapFeedError` 는 "잘못된 인자"(2)가 아니라 외부 오류(1)로 끝난다.
- **공시 원문을 읽을 때 bs4 경고가 찍히지 않는다.** DART 원문은 XML인데 태그를 걷어낸 텍스트만 필요해
  HTML 파서로 읽는다(의도). 그래서 `read_disclosure`·`fetch_document`를 부를 때마다 `XMLParsedAsHTMLWarning`이
  여러 줄 찍혀 오류처럼 보였다. 그 경고만 끈다.
- **Windows에서 CLI 출력을 파일·파이프로 돌려도 멈추지 않는다.** 그때 stdout은 cp949라 ✓·이모지·일부 한자를
  못 쓴다. 지금까지는 `UnicodeEncodeError`가 `ValueError`로 잡혀 "잘못된 인자"(종료 코드 2)처럼 끝났다. CLI가
  표준 출력을 쓸 때는 못 쓰는 글자만 `?`로 바꾼다(인코딩은 그대로).
- **토스 차단 시작일 정정: 2026-11-26 → 2026-10-30 무렵.** quant-airflow 일일 수집의 마지막 성공이
  2026-10-29 17:23(KST), 첫 `400` 이 10-30 17:10 이었다(11-26 은 원인을 처음 확인한 날). 2026-12-06
  재확인: 대시보드(`POST /api/v1/dashboard/wts/news`)·종목별(`GET /api/v2/news/companies/{code}`) 모두
  여전히 `400 invalid-client-state`. 우회하지 않는 방침은 그대로다. README·가이드·`TossBlockedError` 메시지를 맞췄다.

## [0.6.1] - 2026-11-28

### Added

- **공식 MCP 레지스트리 자동 등록.** PyPI 배포가 성공하면 `mcp-registry.yml`이 `server.json`을
  `io.github.younghwan91/krx-news-client`로 올린다(GitHub OIDC, 저장할 비밀값 없음). 레지스트리의 PyPI
  소유 확인을 위해 README에 `mcp-name` 주석을 넣었다 -- 0.6.0 README에는 없어 등록할 수 없었다.

## [0.6.0] - 2026-11-28

토스가 세션 없는 요청을 막은 뒤(2026-11-26) 뉴스 절반이 끊긴 것을 공식·공개 소스로 되살린다.
토스 차단을 우회(브라우저 세션·쿠키·헤더 위조)하지 않는다 -- 접근 통제다.

### Added

- **`YonhapScraper` -- 키 없는 연합뉴스 RSS.** 마켓+·경제·산업·전체 섹션 피드를 `NewsArticle`로 돌려준다.
  `tickers`는 제목·요약의 `회사명[005930]` 표기에서 뽑고, `pubDate`는 KST tz로 읽는다. 공개 RSS만 읽고
  기사 페이지는 긁지 않는다. 2026-11-26 확인: robots `Allow: /`(`/rss/` 허용), RSS 안내는 "비상업적
  블로그와 개인 용도만 허용", 피드 `copyright`는 "AI 학습 및 활용 금지". 정직한 User-Agent를 보낸다.
- **`NaverNewsScraper` -- 네이버 검색 API(뉴스).** `from_env()`가 `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`을
  읽고, 없으면 발급 방법을 담은 `NaverKeyMissingError`를 낸다. `search_news(query, tickers=..., since=...)`는
  최신순으로 최대 1,099건(`start` ≤ 1000)까지 넘기고, `display`·`start`·`sort` 범위 밖 인자는 요청 전에
  `ValueError`, API 오류는 `NaverAPIError`(401/403이면 키 안내 포함). 약관(2026-11-26 확인)상 결과 저장·
  캐싱(서버 21일 초과), AI 입력, 제3자 제공이 금지라 README "뉴스 소스와 이용 조건"에 적었다.
- **`TossBlockedError`(`TossResponseError` 하위).** 토스가 `400 invalid-client-state`를 주면 재시도 없이
  이 예외를 올리고 메시지에 대체 소스를 적는다. `scrape_news(strict=False)`도, `fetch_article_detail`
  (원래 400을 `None`으로 바꾸던 경로)도 이걸 삼키지 않는다 -- 조용한 0건·None이 되지 않게.
- `NewsSource.NAVER`·`NewsSource.YONHAP`.
- **`krx-news` CLI.** `uvx krx-news-client`(또는 설치 후 `krx-news`) 한 줄이면 키 없이 연합뉴스 마켓+ 최신
  기사가 나온다. `watch`(새 기사 60초·공시 5분 간격, 처음 본 것만), `dart`(종목·제목 키워드·시장 필터),
  `doc`(공시 원문 텍스트), `search`(네이버), `--json`. 표준 라이브러리 `argparse`만 써 의존성이 늘지 않는다.
  폴링 간격 하한(RSS 30초, DART 120초)을 둬 공개 피드와 DART 일한도를 지킨다 -- DART 전체 시장 검색은
  한 번에 수십 호출이라 `watch`는 오늘 공시만 본다.
- **MCP 서버 `krx-news-client-mcp`(`krx-news-client[mcp]`).** 도구 `recent_disclosures`·`read_disclosure`와
  프롬프트 `disclosure_briefing`. DART 전용이다 -- 연합뉴스 RSS("AI 학습 및 활용 금지")와 네이버 검색 API
  (AI 입력 금지)는 약관상 LLM 입력으로 줄 수 없어 넣지 않았다. 잘못된 인자·DART 오류는 메시지째 돌려줘
  에이전트가 고쳐 부를 수 있게 했다. MCP 레지스트리용 `server.json`.
- **`krx_news_client.queries`.** CLI 와 MCP 가 같이 쓰는 `recent_disclosures`(0~7일, 접수번호 역순)·
  `disclosure_text`·`stock_code`. 잘못된 종목코드·기간·접수번호는 요청 전에 `ValueError`. 2026-11-27 실 DART로
  `dart`·`doc`·MCP stdio 왕복을 확인했고, 방금 접수된 공시는 원문이 아직 없어 DART가 `014`를 준다(한 줄 오류로 보임).

### Changed

- **README 빠른 시작과 갤러리가 동작하는 소스로 시작한다.** 빠른 시작은 키 없는 `YonhapScraper`,
  갤러리는 DART·연합뉴스·네이버로 바꿨다. 토스 기사 본문을 LLM에 넣던 조각은 뉴스 소스 약관이 AI 이용을
  막아서 DART 공시 원문을 LLM 입력으로 만드는 조각으로 바꿨다. `examples/`·`llms.txt`·가이드도 맞췄다.
- 토스 소스는 지우지 않았다. 토스가 다시 열리면 그대로 동작한다.

### Fixed

- `Deduplicator`의 `max_size`가 1 미만이면 생성 시 `ValueError`를 발생시킨다.

## [0.5.1] - 2026-11-26

코드 변경은 없다. PyPI 페이지에 링크·키워드가 비어 있던 것을 채우는 메타데이터 릴리스다.

### Added

- **PyPI 메타데이터.** `project_urls`(Homepage·Documentation·Repository·Issues·Changelog),
  `keywords`, 분류자(라이선스·대상·`Typing :: Typed`)를 `pyproject.toml`에 넣었다.
- **[다른 방법과 비교](docs/comparison.md)(영문 `comparison.en.md`).** OpenDART 직접 호출·네이버·
  pykrx·FinanceDataReader가 다루는 범위와 코드 비교. 다른 도구 설명은 각 공식 문서 기준(2026-11-26 확인).
- **README 예제 갤러리와 실행 테스트.** 공시 알림·종목 뉴스 타임라인·뉴스+공시 타임라인·LLM 입력·
  공시 원문 5개 조각과 3줄 빠른 시작을 `tests/test_readme_gallery.py`가 목 응답으로 실행한다.

### Known issues

- **토스 요청이 `400 invalid-client-state`로 거절된다(2026-11-26 실측).** 대시보드 뉴스·종목별
  뉴스 모두 같은 응답이다. 브라우저에서는 `deviceId`·`SESSION` 등 세션 쿠키와 `app-version`·
  `browser-tab-id` 헤더가 붙은 요청이 200을 받는다(Playwright로 확인). 종목별 뉴스 화면은
  `/api/v2/news/companies/{code}/cursor` 경로도 쓴다. DART 기능은 영향이 없다.

## [0.5.0] - 2026-11-21

### Added

- **`TossScraper.fetch_article_detail_raw()`.** 기사 상세 응답의 `result.kr` dict를
  그대로 돌려준다. `NewsArticle`이 버리는 본문 블록 구조(`type`·이미지)·`source.code`가
  필요한 호출부용 raw 경로로, `company_news_page`와 같은 성격이다. daytrade-it이
  원본 payload를 아카이브하려고 같은 요청을 따로 짜고 있던 것을 여기로 옮겼다.
  `fetch_article_detail`은 이 위에서 파싱만 한다.
- **`py.typed` 마커.** 타입 힌트를 소비자의 mypy/pyright가 읽는다(kiwoom-client와 동일).

### Fixed

- **토스 종목별 뉴스의 오프셋 한계(10,000건)에서 `scrape_company_news`가 HTTP 400으로
  죽었다.** `number × size > 10,000`이면 토스가 400 `bad-request.pagination-limit`을
  준다(2026-10-05 실측: size=100이면 101페이지, size=50이면 201페이지 — 페이지 수가 아니라
  오프셋 기준). 이제 그 직전 페이지에서 경고 로그를 남기고 모은 결과를 돌려준다. 토스가
  한계를 더 낮춰 2페이지 이후에 같은 400이 와도 마찬가지로 멈춘다(1페이지부터 400이면
  다른 문제라 그대로 올린다). `company_news_page`는 요청을 보내기 전에 `ValueError`.
- **`page_size > 100`이면 토스가 오류 없이 빈 페이지를 줘서 조용한 0건이 됐다.**
  `size`를 1~100으로 검사해 `ValueError`를 낸다.

### Security

- **로그에 DART API 키가 찍히던 것을 막았다.** 키는 URL 쿼리(`crtfc_key`)로만 보낼 수 있어
  httpx 의 `HTTP Request: GET …` INFO 로그, `HTTPStatusError` 메시지(`for url '…'`),
  재시도 경고와 `scrape_disclosures` 의 예외 로그에 그대로 남았다(`logging.basicConfig(level=INFO)`
  만 켜도 터미널·CI 출력에 노출). 이제 `DartScraper` 를 만들 때 `httpx`·`httpcore`·라이브러리
  로거에 마스킹 필터를 한 번 걸고, 올리는 httpx 예외의 메시지에서도 값을 `crtfc_key=***` 로
  바꾼다. 로그 레벨은 건드리지 않는다. 직접 URL 을 로그에 쓰는 호출부는 `mask_secrets()` 를 쓸 것.

## [0.4.0] - 2026-09-15

### Added

- 토스 기사 상세(`fetch_article_detail`)·종목별 뉴스(`scrape_company_news`·`company_news_page`),
  `news_id_from_url`·`normalize_stock_code`·`TossResponseError`.
- DART 원문(`fetch_document`)·3개월 분할 검색(`search_disclosures_range`·`quarter_ranges`)·
  `from_env`·`is_correction`.
- `Deduplicator`(폴링용 중복 제거), `async with` 지원.
- `NewsArticle`에 `news_id`·`news_type`·`nation`·`sentiment`·`original_url`,
  `Disclosure`에 `rcept_no`·`corp_code`·`corp_cls`·`rm`·`is_correction`.

### Fixed

- 같은 스크레이퍼로 `asyncio.run`을 두 번 부르면 두 번째 호출이 조용히 결측됐다
  (이벤트 루프가 바뀌면 HTTP 클라이언트를 새로 만든다).
