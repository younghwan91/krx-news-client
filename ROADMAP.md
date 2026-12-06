# ROADMAP

[AUDIT_MASTER.md](AUDIT_MASTER.md) 에서 아직 남은 [Medium]·[Low] 결함을 묶고 순서를 정한 문서다. 뒤쪽에는 코드에 근거한 구조 확장 방향을 적었다.
구조는 [ARCHITECTURE.md](ARCHITECTURE.md), 파일별 소견은 [docs/code_reviews/](docs/code_reviews/README.md) 를 본다.

- 기준: `main` `4b7f311` (2026-12-07). 감사 문서는 #43 이 처음 넣었고, #46 이 6절(M4–M6, 그 밖 Low)을 더한 판을 따른다.
- 끝난 것: C1·H1·H2 는 #44 에서 고쳤다. 엣지 케이스 테스트는 #45 에서 들어왔다.
- 진행 중인 PR:
  - #47: 타입 힌트·docstring. 네이버의 쓰지 않는 로거도 지운다.
  - #50: CI 에 mypy 잡을 넣고 pre-commit 을 둔다.
- 이 레포가 하지 않는 일은 CLAUDE.md "설계 결정" 을 따른다. 서버·스케줄러·저장 계층을 다시 넣지 않고, 토스 WTS 수급·호가·순위도 넣지 않는다. 이 로드맵도 그 범위 안에서만 움직인다.

## 1. 우선순위

등급은 AUDIT_MASTER 의 기준을 따른다. 같은 등급 안에서는 아래 순서로 정했다.

1. 조용히 틀린 결과를 돌려준다
2. 장애가 다른 기능까지 번진다
3. 비용·성능만 문제다

| 순위 | 이슈 | 감사 ID | 요지 | 왜 이 순서인가 |
|---|---|---|---|---|
| 1 | [#53](https://github.com/younghwan91/krx-news-client/issues/53) | M5 | `tickers="005930"` 처럼 문자열 하나를 주면 글자 단위로 쪼개진다 | 조용한 0건이다. 가장 흔한 호출 실수에서 난다 |
| 2 | [#52](https://github.com/younghwan91/krx-news-client/issues/52) | M4 | `watch` 가 DART 오류 한 번에 뉴스 폴링까지 멈춘다 | 폴링이 관용이어야 한다는 원칙을 어긴다. 장중 장애로 이어진다 |
| 3 | [#54](https://github.com/younghwan91/krx-news-client/issues/54) | S1 | `--csv` 에 수식 주입(CSV injection) 방지가 없다 | 제3자 콘텐츠가 엑셀에서 실행된다. 이슈 라벨은 high 다 |
| 4 | [#60](https://github.com/younghwan91/krx-news-client/issues/60) | M6 | 전 종목 경로에서 `rcept_no` 중복을 걷어내지 않는다 | 백테스트 입력에 중복이 생긴다(PLAUSIBLE) |
| 5 | [#55](https://github.com/younghwan91/krx-news-client/issues/55) | M2 | 비JSON 응답·깨진 zip 이 엉뚱한 예외가 된다(종료 코드 2, 트레이스백) | 오류 종류가 틀려 MCP 모델과 CLI 사용자를 잘못 이끈다 |
| 6 | [#56](https://github.com/younghwan91/krx-news-client/issues/56) | M1 | `quarter_ranges` 가 역순 기간이면 0건을 돌려준다 | 엄격 백필 경로의 조용한 0건이다. 고치는 데 한 줄이면 된다(good first issue) |
| 7 | [#57](https://github.com/younghwan91/krx-news-client/issues/57) | M3 | `doctor` 가 첫 키만 검사한다 | 예비 키 오타를 놓쳐 두 번에 한 번 `010` 이 난다 |
| 8 | [#58](https://github.com/younghwan91/krx-news-client/issues/58) | P1·P4 | `limit` 을 채운 뒤에도 마지막 페이지까지 받는다. `watch` 는 바퀴마다 다시 받는다 | 키 일 한도를 먹는다. DART 정렬 순서를 실제 요청으로 확인한 뒤에 손댄다 |
| 9 | [#59](https://github.com/younghwan91/krx-news-client/issues/59) | P2·P3 | `corpCode.xml`·원문 파싱이 이벤트 루프를 막는다. 압축 해제 상한이 없다 | MCP 서버 응답이 멈춘다. 결과는 맞다 |
| 10 | [#61](https://github.com/younghwan91/krx-news-client/issues/61) | L1–L3, 6절 Low | 소문자 코드, `now()` 로 채운 시각, `watch` 첫 화면, 네이버 1,000건, `null` 필드, KST 날짜 | 드문 경계들이다. 항목마다 따로 PR 로 보내도 된다 |

### 1.1 아직 이슈가 없는 [Low] 항목

모두 Low 다. 필요해지면 묶어서 이슈로 만든다.

| 묶음 | 감사 ID | 요지 | 위치 |
|---|---|---|---|
| 입력 경계 | L4 | CLI 가 `DART_API_KEY` 만 보고 키 유무를 판단한다. `_2`·`_3` 만 있으면 이름 해석과 `watch` 공시가 꺼진다 | `cli.py` `_codes`, `_cmd_watch` |
| 입력 경계 | L5 | 토스 대시보드 파서가 형식 변경을 `strict=True` 에서도 `[]` 로 삼킨다. 토스가 막혀 있어 지금은 영향이 없다 | `scrapers/toss.py` `scrape_news` |
| 입력 경계 | 6절 | 모델이 시간대 없는(naive) datetime 을 받는다. 9시간 밀림(86cc785)과 같은 종류다 | `models/schemas.py` `published_at` |
| 입력 경계 | 6절 | `Deduplicator` 에 `max_size` 보다 큰 묶음이 오면, 같은 항목을 폴링 때마다 새것으로 낸다 | `dedup.py` `filter_new` |
| 입력 경계 | 6절 | MCP `limit`·`max_chars` 에 상한이 없다 | `mcp_server.py` |
| 동시성 | 6절 | 키 회전 커서(`_key_cursor`)를 인스턴스가 공유한다. `gather` 로 동시에 쓰면 한도 초과로 오판할 수 있다 | `scrapers/dart.py` `_next_key` |
| 성능 | P5–P8 | 회사별 조회를 하나씩 기다린다. 회사 목록 첫 로드가 겹칠 수 있다. MCP 가 호출마다 클라이언트를 새로 연다. `_suggest` 가 색인을 다시 만든다. 네이버 `sim` 정렬에는 조기 종료가 없다 | `queries.py`, `companies.py`, `mcp_server.py`, `scrapers/naver.py` |
| 보안·CI 위생 | S2–S4 | `.gitignore` 가 `.env.*` 를 막지 않는다. `ci.yml` 에 `permissions` 가 없다(#50 이 `contents: read` 를 더한다). `publish.yml` 은 태그·버전 일치를 검사하지 않고, 배포 전 테스트가 없으며, 액션 ref 가 움직인다. `hashlib.md5` 에 `usedforsecurity=False` 가 없다(FIPS) | `.gitignore`, `.github/workflows/`, `scrapers/base.py` |
| 데드 코드 | 4절 | 중복 구현을 한 곳으로 모은다: `_since_to_datetime`, `parse_pub_date`=`parse_rss_date`, `_TAG_RE`. `mcp_types` import 는 `mcp.types` 로 바꾼다. scripts 의 `SERIES` 와 `--with numpy` 도 정리한다 | `scrapers/toss.py`, `scrapers/naver.py`, `scrapers/yonhap.py`, `mcp_server.py`, `scripts/` |
| 점검 | 6절 | `doctor` 가 mcp 2.x 인지까지는 보지 않는다 | `doctor.py` |

## 2. 묶음별 진행 순서

1. **조용한 오답 막기**: #53 → #60 → #56. 결과가 백테스트·실매매 입력이라 가장 먼저 한다(CLAUDE.md "공통 데이터 로직").
2. **장애 격리와 오류 종류**: #52 → #55 → #57. 폴링은 관용, 한 번 부르는 조회는 엄격이라는 구분을 끝까지 맞춘다.
3. **출력 안전**: #54. CSV 를 내보내는 곳은 `_write_csv` 하나뿐이다. 지금 고치면 앞으로 생길 내보내기(#41 예제 등)도 같은 규칙을 탄다.
4. **비용·성능**: #58 → #59 → 1.1 의 성능 묶음. #58 은 DART `list.json` 의 정렬을 실제 요청으로 확인해야 한다. 그 확인은 키 한도를 먹으므로 사용자 확인 뒤에 한다.
5. **경계·위생**: #61 과 1.1 표. 서로 독립이라 good first issue 로 열어 둘 수 있다.

## 3. 구조 확장 방향

새 기능보다 지금 구조의 이음매를 단단히 하는 쪽이다. 하나하나가 위 결함 몇 개를 한 번에 없앤다.

### 3.1 종목코드·시간·텍스트 유틸을 중립 모듈로

- 지금 상태:
  - `queries.py` 와 `companies.py` 는 `normalize_stock_code` 하나 때문에 차단된 `scrapers/toss.py` 를 import 한다(ARCHITECTURE 4절).
  - 같은 함수가 여러 곳에 있다:
    - `_since_to_datetime`: `toss.py`, `naver.py`
    - `parse_pub_date`·`parse_rss_date`: `naver.py`, `yonhap.py`
    - `_TAG_RE`: `toss.py`, `naver.py`
- 방향:
  - 종목코드 규칙(`normalize_stock_code`·`looks_like_code`·`check_ticker`·`extract_tickers`)은 의존 없는 `tickers.py` 하나에 모은다. 시간 변환은 `models/schemas.py` 의 `KST` 곁에 둔다.
  - 공개 이름은 기존 모듈에서 다시 내보내 호환을 지킨다.
- 효과:
  - L1(소문자 코드)과 M5(문자열 `tickers`)를 한 곳에서 고칠 수 있다.
  - naive datetime 거부(1.1)도 같은 자리에 둔다.

### 3.2 예외에 공통 기반 클래스

- 지금 상태: 소스마다 예외의 기반이 다르다.
  - `DartAPIError`·`DartQuotaExceededError` 는 `Exception`
  - `NaverAPIError` 는 `RuntimeError`
  - `YonhapFeedError`·`TossResponseError` 는 `ValueError`

  그래서 CLI 종료 코드와 MCP `expected_errors` 가 except 순서에 기댄다. H2 의 "외부 오류가 인자 오류(2)로 끝난다" 가 바로 이 문제였다.
- 방향:
  - `KrxNewsError` 를 두고 그 아래에 `SourceError`(외부 서비스 → 종료 코드 1)를 둔다. 기존 기반도 함께 상속해 `except ValueError` 를 쓰는 사용자 코드는 그대로 돈다.
  - CLI 와 MCP 는 `SourceError` 하나만 잡는다.
- 효과: M2(비JSON → `DartAPIError`)를 고칠 때 오류가 어느 분기로 갈지 분명해진다.

### 3.3 DART 페이지 이터레이터와 멈춤 조건

- 지금 상태: `scrape_disclosures` 는 마지막 페이지까지 다 받은 뒤 목록을 돌려준다. `queries` 는 그 뒤에야 `limit` 으로 자른다.
- 방향:
  - 페이지 단위 비동기 이터레이터(`iter_disclosure_pages`)를 두고, 그 위에 엄격·관용 래퍼를 얹는다. 기존 시그니처는 유지한다.
  - 멈춤 조건은 두 가지다:
    - `limit` 건이 필터를 통과했다(#58).
    - 한 페이지가 모두 이미 본 접수번호다(`watch`, P4).
- 효과: `watch` 의 DART 부분을 바퀴마다 1호출 안팎으로 줄인다. #52 의 "DART 부분만 `try`" 도 이 경계에 둔다.
- 전제: DART 정렬 순서를 실제 요청으로 확인한 뒤에 바꾼다.

### 3.4 CPU 작업을 이벤트 루프 밖으로

- `corpCode.xml` 은 스트리밍 파싱(`iterparse`)으로 읽고, 원문 변환과 함께 `asyncio.to_thread` 로 넘긴다(#59).
- 압축 해제 크기에는 상한을 둔다.
- MCP 서버처럼 오래 사는 호출자에서 효과가 크다.

### 3.5 스크레이퍼 수명

- 지금 상태: `easy` 는 호출마다 스크레이퍼를 열고 닫는다. MCP 도 도구 호출마다 그렇게 한다.
- 방향: MCP 는 `build_server` 안에서 `DartScraper` 하나를 지연 생성해 재사용한다(P7). 키 회전 커서는 그때 `asyncio.Lock` 으로 감싸거나 호출마다 따로 둔다(1.1 동시성).
- `easy` 의 호출마다 열고 닫는 방식은 단순함이 장점이라 그대로 둔다.

### 3.6 출력 계층 한 곳에

- 지금 상태: 평면 dict 로 바꾸는 곳(`disclosure_row`), CSV 를 쓰는 곳(`_write_csv`), DataFrame 으로 바꾸는 곳(`to_dataframe`)이 흩어져 있다.
- 방향: 셋을 한 모듈에 모은다. 그 모듈이 한꺼번에 지킨다:
  - CSV 수식 이스케이프(#54)
  - KST 날짜 변환(#61)
  - 열 순서
- 효과: `watch --json`(#48) 과 `dart --since`(#49) 같은 새 출력도 같은 규칙을 탄다.

### 3.7 품질 게이트 래칫

- #50 이 mypy 잡과 pre-commit 을 넣는다.
- 아직 깨끗하지 않은 모듈은 `pyproject.toml` `[tool.mypy]` 의 모듈별 예외로 기준선을 잡는다. #47(타입 힌트)이 머지되면 그 예외를 하나씩 지운다.
- 그다음 `check_untyped_defs`, 그다음 `disallow_untyped_defs` 순으로 올린다.
