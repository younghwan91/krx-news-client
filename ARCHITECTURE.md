# ARCHITECTURE

krx-news-client 의 구조·데이터 흐름·외부 의존을 한곳에 정리한 참조 문서다. 사용법은 [README](README.md), 상세 API 는
[가이드](docs/guide.md), 알려진 결함과 수정 계획은 [AUDIT_MASTER.md](AUDIT_MASTER.md) 에 있다.

- 기준 커밋: `4d2096a` (main). `path:line` 은 모두 이 커밋 기준이다.
- 이 라이브러리는 **서버가 아니다.** 스케줄러·DB·디스크 캐시가 없고, 저장은 호출자 몫이다(CLAUDE.md "설계 결정").

## 1. 한눈에 보기

```mermaid
flowchart LR
    subgraph entry["진입점"]
        easy["easy.py<br/>동기 함수"]
        cli["cli.py<br/>krx-news"]
        mcp["mcp_server.py<br/>MCP stdio"]
        cls["비동기 클래스<br/>DartScraper 등"]
    end
    subgraph core["공통 계층"]
        queries["queries.py<br/>공시 조회·필터·정렬"]
        companies["companies.py<br/>회사명↔종목코드, 24h 메모리 캐시"]
    end
    subgraph scrapers["scrapers/"]
        base["base.py<br/>httpx·throttle·retry"]
        dart["dart.py"]
        yna["yonhap.py"]
        naver["naver.py"]
        toss["toss.py (차단)"]
    end
    models["models/schemas.py<br/>NewsArticle·Disclosure·Company"]
    out["출력<br/>모델 / DataFrame / JSON / CSV / MCP dict"]

    easy --> queries & companies & yna & naver
    cli --> queries & yna & naver
    mcp --> queries
    queries --> companies --> dart
    queries --> dart
    cls --> dart & yna & naver & toss
    dart & yna & naver & toss --> base --> models --> out
```

## 2. 디렉터리와 역할

```text
src/krx_news_client/
  __init__.py        공개 API 재노출 (__init__.py:3-79)
  easy.py            동기 한 줄 함수: get_news·search_news·get_disclosures·read_disclosure·find_company
  queries.py         easy·CLI·MCP 가 함께 쓰는 DART 조회 규칙 (기간 상한·종목 경로 선택·정렬·limit)
  companies.py       DART corpCode 기반 회사 디렉터리, 이름/코드 해석, 프로세스 메모리 24시간 캐시
  cli.py             `krx-news` argparse CLI (news/watch/dart/doc/search/doctor/mcp)
  doctor.py          키·네트워크·선택 설치 점검
  mcp_server.py      MCP 서버(DART 전용): 도구 2개 + 프롬프트 1개
  dedup.py           폴링용 Deduplicator (LRU, 기본 50,000 키)
  redact.py          DART 키(crtfc_key) 를 로그·예외 메시지에서 가림
  frame.py           to_dataframe (pandas 선택 설치)
  settings.py        환경변수 이름·Settings.from_env·HTTP/조회/watch/캐시 기본값 (frozen dataclass, 의존 없음)
  models/schemas.py  pydantic 모델·Enum·KST·is_correction
  models/payloads.py 모듈 경계의 dict 모양(TypedDict): DART list.json 원본, DisclosureRow
  scrapers/base.py   BaseScraper: 루프별 httpx 클라이언트, throttle, 재시도, id 해시
  scrapers/dart.py   DartScraper: list.json·corpCode.xml·document.xml, 키 회전
  scrapers/naver.py  NaverNewsScraper: 네이버 뉴스 검색 공식 API
  scrapers/yonhap.py YonhapScraper: 연합뉴스 섹션 RSS
  scrapers/toss.py   TossScraper: 비공식 API, 2026-10-30 무렵부터 차단(TossBlockedError)
tests/               pytest + pytest-httpx 목. README 코드 조각도 실행한다(test_readme_gallery.py)
scripts/             문서 그림 생성(개발용, 휠에 포함되지 않음 pyproject.toml:67-68)
examples/            basic_usage.py(동기), stock_alert.py(폴링)
docs/                guide·comparison(한/영), images/
.github/workflows/   ci·commit-identity·publish·mcp-registry
```

## 3. 진입점

| 진입점 | 위치 | 비고 |
|---|---|---|
| 콘솔 스크립트 `krx-news`, `krx-news-client` | pyproject.toml:34-38 → `cli:main` | 인자가 없거나 첫 인자가 옵션이면 `news` (cli.py:392-393) |
| 콘솔 스크립트 `krx-news-client-mcp` | pyproject.toml:34-38 → `mcp_server:main` | stdio 전송 (mcp_server.py:170) |
| 동기 함수 | easy.py:42, :70, :95, :133, :146 | 호출마다 스크레이퍼를 열고 닫는다. 실행 중인 루프(Jupyter) 안이면 작업 스레드의 새 루프에서 돈다 (easy.py:29-35) |
| 비동기 클래스 | dart.py:136, yonhap.py:79, naver.py:89, toss.py:161 | 폴링·백필용. `async with` 로 연다 |
| MCP 도구 | mcp_server.py:92 `recent_disclosures`, :129 `read_disclosure`, :142 프롬프트 `disclosure_briefing` | 모두 읽기 전용. 뉴스 도구는 약관 때문에 넣지 않는다 (mcp_server.py:7-10) |

## 4. 모듈 의존 그래프

최상위 import 기준. 점선은 함수 안의 지연 import 로, 순환을 끊는 용도다.

```mermaid
flowchart TD
    init["__init__"] --> easy & companies & dedup & frame & redact & schemas
    init --> base & dart & naver & toss & yonhap
    easy --> queries & companies & schemas & dart & naver & yonhap
    queries --> companies & schemas & dart & toss
    companies --> schemas & dart & toss
    cli --> dedup & doctor & schemas & queries & dart & naver & yonhap
    cli -.-> mcp_server
    mcp_server --> queries & dart
    mcp_server -.-> cli
    doctor --> schemas & dart & naver & yonhap
    doctor -.-> cli
    dedup --> schemas
    base --> schemas & redact
    dart --> schemas & redact & base
    naver --> schemas & base & yonhap
    toss --> schemas & base
    yonhap --> schemas & base
    frame -.-> pandas[(pandas)]
    mcp_server -.-> mcpsdk[(mcp SDK)]
```

- `queries`·`companies` 가 `scrapers.toss` 를 import 하는 것은 `normalize_stock_code` 하나 때문이다 (queries.py:12-15, companies.py:21-23).
- `naver` 는 종목코드 추출 정규식을 `yonhap.extract_tickers` 에서 빌려 쓴다 (naver.py:34-36).

## 5. 호출 흐름

### 5.1 `get_disclosures(tickers, keyword, days, market, include_corrections, limit)`

```mermaid
sequenceDiagram
    participant U as 호출자
    participant E as easy.get_disclosures
    participant Q as queries.recent_disclosures
    participant C as companies
    participant D as DartScraper
    participant API as opendart.fss.or.kr

    U->>E: (["삼성전자"], days=365)
    E->>Q: _run(...) / DartScraper(api_key) 또는 from_env()
    Q->>Q: check_ticker 각 값 (요청 전 검증, queries.py:93)
    alt 종목 1~10개 (queries.py:94)
        Q->>C: load_companies(dart) — 24h 메모리 캐시
        C->>D: fetch_companies() (캐시 miss 일 때만)
        D->>API: GET /api/corpCode.xml (zip ~3.6MB)
        C-->>Q: CompanyDirectory.resolve(t) → Company
        loop 회사마다
            Q->>D: scrape_disclosures(corp_code=…)  기간 ≤ 3660일
            D->>API: GET /api/list.json (page_count=100, 페이지 반복)
        end
        Q->>Q: rcept_no 로 중복 제거 (queries.py:117)
    else 종목 0개 또는 11개 이상
        Q->>C: ticker_codes — 이름이 섞였을 때만 corpCode 조회
        Q->>D: scrape_disclosures()  기간 ≤ 7일
        D->>API: GET /api/list.json (전 종목, 페이지 반복)
    end
    Q->>Q: 종목·키워드·정정 필터 → rcept_no 내림차순 → limit (queries.py:122-131)
    Q-->>U: list[Disclosure]
```

- 날짜 범위는 KST 로 계산한다: `bgn_de = 오늘(KST) − days` (queries.py:105-107).
- `recent_disclosures` 는 기본이 엄격(`strict=True`)이라 DART 오류·HTTP 오류를 그대로 올린다. `scrape_disclosures(strict=True)` 를 거친다(#44). `scrape_disclosures` 의 기본값은 폴링용 관용이다. 한도 소진(`DartQuotaExceededError`)이 아닌 오류는 로그로 남기고, 그때까지 모은 것을 돌려준다. `krx-news watch` 는 엄격하게 부르고 오류를 직접 받아, stderr 에 한 줄 알린 뒤 다음 주기에 다시 시도한다.

### 5.2 나머지 진입점

| 진입점 | 흐름 |
|---|---|
| `get_news(feeds, tickers, limit)` | `YonhapScraper.scrape_news(names, strict=True)` (yonhap.py:93) → 피드마다 `GET https://www.yna.co.kr/rss/{feed}.xml` → `parse_feed` (lxml, 형식 오류는 `YonhapFeedError`) → 피드 간 `id` 중복 제거, 최신순 (yonhap.py:116-118) → 종목 교집합 필터, limit (easy.py:66-67) |
| `search_news(query, limit, since, tickers)` | `NaverNewsScraper.from_env()` (키 없으면 `NaverKeyMissingError`) → `search_news` 가 `start ≤ 1000` 동안 `GET /v1/search/news.json` 반복 (naver.py:163-213) → 짧은 페이지·`since` 이전 페이지에서 멈춤 → `id` 중복 제거 |
| `read_disclosure(rcept_no, max_chars)` | `queries.disclosure_text` 가 14자리·`max_chars ≥ 1` 검증 (queries.py:139-142) → `fetch_document` → `GET /api/document.xml` zip → `_unzip_document` (utf-8→cp949 디코드, lxml 파서로 글만 모음) → 파일별 `## 이름` 으로 이어 붙이고 `max_chars` 에서 자른다 (queries.py:146-150) |
| `find_company(name_or_code)` | `load_companies` (캐시) → `CompanyDirectory.resolve` (companies.py:80). 같은 이름이 여럿이면 최신 `modify_date`, 동률이면 후보를 담은 `ValueError` |
| `krx-news watch` | 간격 하한 검사(뉴스 30초, 공시 120초, cli.py:46-48) → `_codes` 로 `-t` 해석 → 루프: 연합뉴스(실패한 섹션은 건너뜀) + 공시 주기가 되면 `recent_disclosures(days=0)` → `Deduplicator.filter_new` → `(published_at, rcept_no)` 정렬 출력 (cli.py:225-287) |
| `krx-news dart --csv FILE` | `--csv` 이면 limit 기본값을 적용하지 않는다 (cli.py:395) → `recent_disclosures` → `disclosure_row` → `utf-8-sig` CSV (cli.py:125-134) |
| `krx-news doctor` | `run_doctor` (doctor.py:140): 연합뉴스 피드 1회, DART `list.json` 오늘 1페이지, 네이버(키가 있을 때만) 1회, pandas·mcp 설치 여부. 키 값은 찍지 않는다. 켜 둔 것이 실패할 때만 종료 코드 1 |
| MCP `recent_disclosures` | `expected_errors` 가 `ValueError`·`DartAPIError`·`DartQuotaExceededError` 를 `ToolError` 로 바꾼다 (mcp_server.py:77-90) → `queries.recent_disclosures(limit=30 기본)` → `disclosure_row` dict 목록 |

## 6. 데이터 파이프라인 (입력 → 정규화 → 출력)

| 필드 | DART list.json | 연합뉴스 RSS | 네이버 검색 | 토스(차단) |
|---|---|---|---|---|
| `id` | `make_article_id` = `"{source}:" + md5(url)[:12]` (base.py:51-53) | 같음 | 같음 | 같음 |
| `url` | `dart.fss.or.kr/dsaf001/main.do?rcept_no=` (dart.py:31) | RSS `link`/`guid` | `link`/`originallink` | `build_article_url(news_id)` (toss.py:110-117) |
| `published_at` (KST tz) | `rcept_dt` 00:00 KST, 파싱 실패 시 now(KST) (dart.py:439-445) | RFC822 `pubDate` → KST (yonhap.py:66-76) | 같음 (naver.py:77-86) | `createdAt`, naive 면 KST (toss.py:462-478) |
| 종목 | `ticker = stock_code` (dart.py:454) | 제목·요약의 `[종목코드]` 정규식 (yonhap.py:48, :57-63) | 호출자 `tickers` + 같은 정규식 (naver.py:237-243) | `relatedStocks`/`stockCodes` (toss.py:453-460) |
| 그 밖 | `rcept_no`, `corp_code`, `corp_cls`, `rm`, `is_correction(report_nm)` | `news_id`(AKR…), `nation="KR"` | 태그·엔티티 제거한 요약, `original_url` | `sentiment`, `original_url` 등 |

- 모든 시각은 tz-aware KST 다. naive 로 바뀌면 소비자 DB 의 `timestamptz` 에서 9시간 밀린다(86cc785 전례, schemas.py:15-22).
- 중복 키: 기사는 `id`, 공시는 `"dart:{rcept_no}"` (dedup.py:20-24).
- 정렬: 뉴스는 `published_at` 최신순, 공시는 `rcept_no` 내림차순 (`rcept_dt` 에 시각이 없어서, queries.py:129-130).
- 출력 형식:
  - 모델: `NewsArticle`, `Disclosure`, `DisclosureDocument`, `Company`(frozen) (schemas.py:51, :73, :90, :99)
  - `disclosure_row`: rcept_no·date·company·ticker·title·market·is_correction·url 평면 dict (queries.py:153-164)
  - CLI `--json`: `ensure_ascii=False`, indent 2. `--csv`: `utf-8-sig`, 목록 필드는 공백으로 이음
  - `to_dataframe`: Enum → 문자열, 앞 열 고정(`LEAD_COLUMNS`), KST tz 유지 (frame.py:19-45)

## 7. 외부 API

| 소스 | 엔드포인트 | 인증 | 한도·제약 | timeout / retry / throttle | 이용 조건 |
|---|---|---|---|---|---|
| DART (`https://opendart.fss.or.kr/api`, dart.py:138) | `GET /list.json` (:233), `GET /corpCode.xml` (:310), `GET /document.xml` (:350) | 쿼리 `crtfc_key`. 키 여러 개를 돌려 쓰고 020(한도)이면 다음 키 (dart.py:189-247) | 키당 일 20,000건. `corp_code` 없이 검색하면 3개월 제한(`quarter_ranges` 로 쪼갬, :74-87). `page_count=100`. 상태 000 정상·013 없음·020 한도 | 15초 / 3회, 429·5xx 만 재시도 / 0초 (base.py:56-67, dart.py:148-149) | 공식 API. 저장·LLM 입력 가능 |
| 연합뉴스 RSS (`https://www.yna.co.kr`) | `GET /rss/{market,economy,industry,news}.xml` (yonhap.py:34-42) | 없음. UA `krx-news-client (+github)` | 피드당 약 120건, 페이지 없음 | 15초 / 3회 / 0.5–1.0초 (yonhap.py:88-89) | 비상업·개인 용도, AI 학습·활용 금지 → MCP 미노출 |
| 네이버 검색 (`https://openapi.naver.com`) | `GET /v1/search/news.json` (naver.py:40) | 헤더 `X-Naver-Client-Id`·`X-Naver-Client-Secret` | 일 25,000건, `display` 1–100, `start` 1–1000 → 질의당 최대 1,099건 | 15초 / 3회 / 0.1초 (naver.py:100-101) | 출처 표시, 저장·캐싱 금지, AI 입력 금지 → MCP·CSV 미제공 |
| 토스(비공식, `https://wts-info-api.tossinvest.com`) | `POST /api/v1/dashboard/wts/news`, `GET /api/v2/news/{id}`, `GET /api/v2/news/companies/{code}` | 없음(Referer·브라우저 UA) | size ≤ 100, number ≥ 1, number×size ≤ 10,000, `lastPage` 불신 | 15초 / 3회(400 차단은 재시도 안 함) / 0.5–1.5초 | 2026-10-30 무렵부터 세션 없는 요청 400 → `TossBlockedError`. 우회하지 않는다 |

재시도 대기: 429 는 `min(60, 2**n * 5)` 초, 5xx·연결 오류는 `2**n` 초 (base.py:140, :154). 재시도가 끝난 예외 메시지에서는 키를 가린다 (base.py:136, :147).

## 8. 환경 변수

| 이름 | 읽는 곳 | 쓰임 | 없을 때 |
|---|---|---|---|
| `DART_API_KEY`, `DART_API_KEY_2`, `DART_API_KEY_3` | `DartScraper.from_env` (dart.py:34, :168-187) | 모든 DART 호출 | `ValueError`(발급처 안내). CLI 는 OS 별 설정 안내 후 종료(cli.py:51-56), MCP 는 `ToolError`, doctor 는 건너뜀 표시 |
| `DART_API_KEY` 단독 검사 | cli.py:148 (`_codes`), cli.py:255 (`watch`) | CLI `-t 회사명` 해석, watch 의 공시 폴링 | 이름 해석 불가(`ValueError`, 종료 2), watch 는 뉴스만 |
| `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET` | naver.py:41-42, :114-127; doctor.py:109-110 | `search_news`, `krx-news search` | `NaverKeyMissingError`(ValueError 하위) |
| `NO_COLOR` | cli.py:72 | ANSI 색 끄기 | TTY 일 때만 색 |

CI 는 환경 변수·시크릿을 쓰지 않는다. 테스트는 `mocked_sources` 가 가짜 값을 넣는다 (tests/conftest.py:93-95).

## 9. 저장소·파일 시스템

- **DB 없음.** 라이브러리는 디스크에 아무것도 쓰지 않는다.
- 메모리 상태: `companies._cache` (24시간, companies.py:26-33, `clear_cache()`), `Deduplicator` (호출자 소유), `BaseScraper` 의 루프별 httpx 클라이언트.
- 파일 쓰기:
  - CLI `--csv FILE`: 사용자가 준 경로 하나 (cli.py:125-134).
  - `scripts/*`: `docs/images/` 의 그림·`hero-data.json` 을 만든다(개발용, 배포 패키지 밖).
- 파일 읽기: 패키지 메타데이터(`importlib.metadata.version`, cli.py:59-65). 테스트는 `tests/fixtures/`·README 를 읽는다.

## 10. 오류 모델

| 예외 | 기반 | 뜻 |
|---|---|---|
| `DartQuotaExceededError` | Exception | 모든 키의 오늘 한도 소진. 관용 경로에서도 올라온다 — "없음"이 아니라 "못 가져옴" |
| `DartAPIError` | Exception | 엄격 경로(`search_disclosures*`·`fetch_companies`·`fetch_document`)의 API 오류. `scrape_disclosures` 는 로그 후 부분 결과 |
| `TossResponseError` / `TossBlockedError` | ValueError | 토스 응답 형식 이상 / 세션 차단(재시도 안 함) |
| `NaverAPIError` | RuntimeError | 네이버 오류·잘못된 응답. 401/403 이면 키 안내 |
| `NaverKeyMissingError` | ValueError | 네이버 키 없음 |
| `YonhapFeedError` | ValueError | RSS 형식 오류. `strict=False` 면 그 피드만 건너뜀 |
| `ValueError` | — | 요청 전 인자 검증 실패, 회사명 해석 실패(후보 포함) |
| `httpx.HTTPStatusError`·`RequestError` | — | 재시도 후에도 실패한 전송 오류(키 마스킹됨) |

CLI 종료 코드 (cli.py:399-409): 130 Ctrl+C, 1 외부 서비스 실패(DART·네이버·연합뉴스·HTTP)·출력 실패·`dart`/`doc` 의 DART 키 없음, 2 그 밖의 `ValueError`(잘못된 인자 등).

## 11. CI/CD

| 워크플로 | 트리거 | 하는 일 | 권한·시크릿 |
|---|---|---|---|
| `ci.yml` | main 대상 push·PR | `ruff check src/ tests/` (핀 없는 최신 ruff), Python 3.11–3.13 에서 `pytest tests/ -v` | 시크릿 없음 |
| `commit-identity.yml` | 모든 push·PR | 소유자 이름으로 된 커밋의 이메일이 허용 목록인지 검사 | `contents: read` |
| `publish.yml` | `v*` 태그 | `python -m build` → PyPI trusted publishing(OIDC) | `id-token: write`, environment `release` |
| `mcp-registry.yml` | PyPI 배포 성공 후 / 수동 | cosign 으로 검증한 `mcp-publisher` 로 `server.json` 을 MCP 레지스트리에 게시 | `id-token: write` |

태그·PyPI 배포는 사람이 정한다(CLAUDE.md "소비자와 릴리스").
