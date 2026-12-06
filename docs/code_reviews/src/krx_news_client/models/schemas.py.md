# src/krx_news_client/models/schemas.py

기준 커밋: ed3ccab

## 2. 역할

라이브러리가 돌려주는 모든 결과의 pydantic 모델과, 모든 모듈이 공유하는 시간대 상수 `KST`·정정 공시 판정을 정의한다(`src/krx_news_client/models/schemas.py:1-108`). 결과는 백테스트·실매매 입력이라 시각(KST tz)·티커·중복 키가 정확해야 한다(CLAUDE.md). 이 파일의 `_now_kst` 주석이 9시간 밀림 사고(2026-09-13, 86cc785)의 기록이다(`schemas.py:15-22`).

모듈 docstring 은 없다.

### 이 모듈을 부르는 곳

| 호출부 | 쓰는 이름 |
|---|---|
| `src/krx_news_client/__init__.py:13-22` | `KST`, `Company`, `Disclosure`, `DisclosureDocument`, `NewsArticle`, `NewsCategory`, `NewsSource`, `is_correction` 를 패키지 최상위로 공개 |
| `src/krx_news_client/scrapers/base.py:13-19` | `KST`, `Disclosure`, `NewsArticle`, `NewsCategory`, `NewsSource` — `_make_article`·`_make_disclosure` (`base.py:165-211`) |
| `src/krx_news_client/scrapers/dart.py:16-24` | `KST`, `Company`, `Disclosure`, `DisclosureDocument`, `NewsArticle`, `NewsSource`, `is_correction` |
| `src/krx_news_client/scrapers/toss.py:12` | `KST`, `NewsArticle`, `NewsCategory`, `NewsSource` |
| `src/krx_news_client/scrapers/naver.py:34` | `KST`, `NewsArticle`, `NewsCategory`, `NewsSource` |
| `src/krx_news_client/scrapers/yonhap.py:29` | `KST`, `NewsArticle`, `NewsCategory`, `NewsSource` |
| `src/krx_news_client/companies.py:21` | `Company` |
| `src/krx_news_client/queries.py:13` | `KST`, `Disclosure` |
| `src/krx_news_client/dedup.py:15` | `Disclosure`, `NewsArticle` |
| `src/krx_news_client/easy.py:21` | `Company`, `Disclosure`, `NewsArticle` |
| `src/krx_news_client/cli.py:30` | `KST`, `Disclosure`, `NewsArticle` |
| `src/krx_news_client/doctor.py:21` | `KST` |
| 테스트 | `tests/test_models.py:5-10`, `tests/test_frame.py:17-25`, `tests/test_companies.py:15-22`, `tests/test_examples.py:17`, `tests/test_scrapers.py:7`, `tests/test_news_sources.py:19-31`, `tests/test_toss_endpoints.py:9`, `tests/test_dart_extras.py:17` |

`frame.py` 는 이 모듈을 import 하지 않는다(docstring 에서 `_now_kst` 주석을 가리킬 뿐, `frame.py:4`).

### 이 모듈이 import 하는 것

- `datetime.datetime`, `enum.StrEnum`(Python 3.11+; `pyproject.toml:7` 이 `>=3.11`), `zoneinfo.ZoneInfo` (`schemas.py:3-5`)
- `pydantic.BaseModel`·`Field` (`schemas.py:7`)

## 3. 공개 인터페이스

### 상수·함수

| 이름 | 종류 | 시그니처/값 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| `KST` | `ZoneInfo` (`schemas.py:9`) | `ZoneInfo("Asia/Seoul")` | — | import 시 `ZoneInfoNotFoundError`(tz 데이터 없을 때) | 라이브러리 전체의 시간대. pandas 열 tz 이름이 `"Asia/Seoul"` 이 되는 근거(`tests/test_readme_gallery.py:98`) |
| `CORRECTION_MARKERS` | `tuple[str, ...]` (`schemas.py:12`) | `("[기재정정]", "[첨부정정]", "[첨부추가]", "[정정]")` | — | — | scalp-it 사전등록 연구가 이 목록에 기대어 바뀌면 그쪽 테스트가 일부러 실패한다(CLAUDE.md) |
| `_now_kst` | 비공개 함수 (`schemas.py:15-22`) | `_now_kst() -> datetime` | 현재 시각, KST tz | 없음 | `collected_at` 기본값 팩토리 |
| `is_correction` | 함수 (`schemas.py:25-32`) | `is_correction(report_nm: str) -> bool` | 제목이 정정·첨부 표시로 **시작**하는가 | 없음 | 앞뒤 공백 제거 후 판정. `None` → `False` |

### `NewsSource(StrEnum)` — `schemas.py:35-39`

| 멤버 | 값 | 만드는 곳 |
|---|---|---|
| `DART` | `"dart"` | `DartScraper.source` (`dart.py:132`) |
| `NAVER` | `"naver"` | `NaverNewsScraper.source` (`naver.py:97`) |
| `TOSS` | `"toss"` | `TossScraper.source` (`toss.py:162`) |
| `YONHAP` | `"yonhap"` | `YonhapScraper.source` (`yonhap.py:86`) |

값은 `id` 접두(`base.py:51-53`)와 `Deduplicator` 공시 키(`dedup.py:23`)에 들어가므로 바꾸면 소비자의 저장된 키가 모두 달라진다.

### `NewsCategory(StrEnum)` — `schemas.py:42-48`

| 멤버 | 값 | 만드는 곳 |
|---|---|---|
| `DISCLOSURE` | `"disclosure"` | src 에서 만드는 곳 없음(테스트 `tests/test_models.py:33`) |
| `MARKET` | `"market"` | 토스 `ALL_HIGHLIGHT` (`toss.py:54`), 토스 상세(`toss.py:290`), 연합 `market` (`yonhap.py:38`), 네이버 `scrape_news` (`naver.py:223`) |
| `STOCK` | `"stock"` | 토스 `SOARING_STOCK` (`toss.py:56`), 토스 종목 뉴스(`toss.py:441`), 네이버 `search_news` 기본(`naver.py:171`) |
| `ECONOMY` | `"economy"` | 연합 `economy`·`industry` (`yonhap.py:39-40`) |
| `ANALYSIS` | `"analysis"` | src 에서 만드는 곳 없음 |
| `BREAKING` | `"breaking"` | 토스 `HOT` (`toss.py:55`), 연합 `news` (`yonhap.py:41`) |

### `NewsArticle(BaseModel)` — `schemas.py:51-70`

| 필드 | 타입 | 기본값 | 검증기 | 의미 |
|---|---|---|---|---|
| `id` | `str` | 필수 | 없음 | `"{source}:{md5(url)[:12]}"` (`base.py:51-53`, `:178`). 중복 제거 키 |
| `source` | `NewsSource` | 필수 | pydantic enum 변환(`"yonhap"` 문자열도 받음) | 출처 |
| `category` | `NewsCategory` | 필수 | enum 변환 | 분류 |
| `title` | `str` | 필수 | 없음 | 제목(소스별로 태그·엔티티 제거) |
| `url` | `str` | 필수 | 없음(URL 형식 검사 없음) | 기사 링크. 토스는 `build_article_url(news_id)` (`toss.py:110-117`) |
| `content` | `str` | `""` | 없음 | 본문. 연합·네이버는 비어 있다 |
| `summary` | `str` | `""` | 없음 | 요약 |
| `tickers` | `list[str]` | `[]` (`default_factory=list`) | 없음(형식 검사 없음) | 관련 종목코드. 한국은 6자리, 해외는 소스 원본 코드(`schemas.py:59-62`) |
| `author` | `str` | `""` | 없음 | 언론사·기자 |
| `published_at` | `datetime` | 필수 | pydantic 기본 파싱만 — **naive 허용** | 발행 시각. 라이브러리 산출물은 모두 KST-aware(토스 오프셋 있는 값은 그 tz) |
| `collected_at` | `datetime` | `_now_kst()` | 없음 | 수집 시각, KST-aware |
| `news_id` | `str` | `""` | 없음 | 소스 고유 기사 ID(토스 newsId, 연합 AKR…) |
| `news_type` | `str` | `""` | 없음 | 토스 `newsType` |
| `nation` | `str` | `""` | 없음 | 대상 시장(토스 KR/US, 연합·네이버는 `"KR"`) |
| `sentiment` | `str` | `""` | 없음 | 토스 상세의 감성 라벨 |
| `original_url` | `str` | `""` | 없음 | 언론사 원문 URL |

### `Disclosure(BaseModel)` — `schemas.py:73-87`

| 필드 | 타입 | 기본값 | 검증기 | 의미 |
|---|---|---|---|---|
| `id` | `str` | 필수 | 없음 | `"dart:{md5(DETAIL_URL)[:12]}"` (`base.py:202`, `dart.py:431`) |
| `source` | `NewsSource` | 필수 | enum 변환 | 항상 `DART` |
| `title` | `str` | 필수 | 없음 | `report_nm.strip()` — 안쪽 공백 덩어리는 남는다(`dart.py:443`) |
| `url` | `str` | 필수 | 없음 | `https://dart.fss.or.kr/dsaf001/main.do?rcept_no=…` (`dart.py:30`) |
| `company` | `str` | 필수 | 없음 | `corp_name` |
| `ticker` | `str` | 필수 | 없음 | `stock_code`. 비상장사는 `""` |
| `disclosure_type` | `str` | `""` | 없음 | 지금은 제목과 같은 값(`dart.py:450`) |
| `published_at` | `datetime` | 필수 | 기본 파싱만 — **naive 허용** | 접수일 00:00 KST(`dart.py:438`); 접수일 파싱 실패 시 수집 시각(`dart.py:439-440`) |
| `collected_at` | `datetime` | `_now_kst()` | 없음 | 수집 시각 |
| `rcept_no` | `str` | `""` | 없음 | DART 접수번호 14자리. 같은 날 순서·중복 제거 키(`queries.py:117`, `:130`, `dedup.py:22-23`) |
| `corp_code` | `str` | `""` | 없음 | DART 고유번호 8자리 |
| `corp_cls` | `str` | `""` | 없음 | `Y`=유가 `K`=코스닥 `N`=코넥스 `E`=기타 |
| `rm` | `str` | `""` | 없음 | DART 비고(유=유가증권시장본부 소관, 정=정정 등) |
| `is_correction` | `bool` | `False` | 없음 | 제목이 정정·첨부 표시로 시작하는가. `DartScraper` 가 `is_correction(report_nm)` 로 채운다(`dart.py:456`). 모델이 제목에서 다시 계산하지 않는다 |

### `DisclosureDocument(BaseModel)` — `schemas.py:90-96`

| 필드 | 타입 | 기본값 | 의미 |
|---|---|---|---|
| `rcept_no` | `str` | 필수 | 요청한 접수번호 |
| `filename` | `str` | 필수 | zip 안 파일 이름 |
| `html` | `str` | 필수 | 원문 마크업(DART HTML/XML) 그대로 |
| `text` | `str` | 필수 | 태그·스타일 제거한 본문(`dart.py:89-95`) |

### `Company(BaseModel)` — `schemas.py:99-108`

`model_config = {"frozen": True}` (`schemas.py:102`) — 불변이고 해시 가능하다. `queries.py:110` 이 `dict.fromkeys` 로 회사 중복을 없앨 때 이 해시에 기댄다.

| 필드 | 타입 | 기본값 | 의미 |
|---|---|---|---|
| `corp_code` | `str` | 필수 | DART 고유번호(8자리). 회사별 공시 검색 키 |
| `name` | `str` | 필수 | DART 정식 회사명(예: 현대자동차) |
| `stock_code` | `str` | 필수 | 종목코드(6자리) |
| `eng_name` | `str` | `""` | 영문 회사명 |
| `modify_date` | `str` | `""` | DART 최종 변경일 `YYYYMMDD`. 동명 회사 선택 기준(`companies.py:97-101`) |

## 4. 데이터 흐름

이 모듈은 HTTP 를 하지 않는다. 흐름은 "스크레이퍼가 원본 → 모델"이다.

```mermaid
flowchart LR
    T["토스 JSON createdAt<br/>(오프셋 없는 KST 벽시계)"] -->|"_parse_date: naive→KST (toss.py:463-478)"| NA[NewsArticle]
    Y["연합 RSS pubDate +0900"] -->|"parse_rss_date → astimezone(KST) (yonhap.py:66-76)"| NA
    N["네이버 pubDate RFC822"] -->|"parse_pub_date → astimezone(KST) (naver.py:77-86)"| NA
    D["DART list.json rcept_dt YYYYMMDD"] -->|"strptime + tzinfo=KST (dart.py:438)"| DI[Disclosure]
    DI -->|"is_correction(report_nm) (dart.py:456)"| DI
    C["corpCode.xml list 행"] -->|"parse_corp_code_xml (dart.py:98-118)"| CO[Company]
    Z["document.xml zip"] -->|"_unzip_document (dart.py:349-365)"| DD[DisclosureDocument]
    NA & DI -->|"collected_at = _now_kst()"| OUT[소비자]
```

- 시간대 규칙: 모든 시각은 tz-aware 로 만든다. 오프셋 없는 원본은 KST 로 간주한다(토스, `since` 인자). 오프셋 있는 원본은 연합·네이버는 KST 로 바꾸고, 토스는 그 오프셋을 그대로 둔다(`toss.py:476-478`). `published_at` 이 없을 때의 대체값도 `datetime.now(tz=KST)` 다(`base.py:187`, `:209`).
- 모델 자체는 이 규칙을 강제하지 않는다 — 생성자에 naive 값을 주면 naive 로 저장된다(7절 L-1).

## 5. 함수·클래스별 상세

### `KST` — `schemas.py:9`

- import 시 한 번 `ZoneInfo("Asia/Seoul")` 를 만든다. IANA tz 데이터베이스가 필요하다. 리눅스·macOS 는 시스템 `/usr/share/zoneinfo` 를 쓰고, 시스템 데이터가 없는 환경(대표적으로 Windows)은 PyPI `tzdata` 패키지가 있어야 한다. 의존성 목록(`pyproject.toml:27-32`)에 `tzdata` 가 없다(7절 H-1).
- 한국은 1988년 이후 서머타임이 없어 2026년 시각에서 오프셋은 항상 +09:00 이다.

### `CORRECTION_MARKERS` — `schemas.py:11-12`

- 제목 접두 네 가지. 순서는 판정에 영향이 없다.

### `_now_kst()` — `schemas.py:15-22`

- `datetime.now(tz=KST)`. naive `datetime.now()` 를 쓰면 `timestamptz`(세션 UTC)에 넣을 때 9시간 미래로 밀린다는 경고가 docstring 에 있다(`:18-20`).

### `is_correction(report_nm)` — `schemas.py:25-32`

- `text = str(report_nm or "").strip()` → `any(text.startswith(m) for m in CORRECTION_MARKERS)`.
- 경계: `""`·`None` → `False`. `"  [기재정정]…"` → 공백 제거 후 `True`. 제목 **뒤**의 `(정정)` 표기(`tests/test_cli_mcp.py:36` 의 `"주요사항보고서(유상증자결정)   (정정)"`)는 `False` — 접두만 본다. DART 비고 `rm` 의 `정` 도 보지 않는다. 둘 다 scalp-it 이 기대는 정의라 의도된 동작이다(CLAUDE.md "정정 표시 목록이 바뀌면 그쪽 테스트가 일부러 실패한다").

### `NewsSource`, `NewsCategory` — `schemas.py:35-48`

- `StrEnum` 이라 멤버가 `str` 하위형이다. `model_dump(mode="json")` 은 값 문자열, `model_dump()` 는 멤버를 돌려준다(그래서 `frame._plain` 이 필요하다, `frame.py:24-25`).

### `NewsArticle` — `schemas.py:51-70`

- 가변 모델(frozen 아님) — 해시 불가. 중복 제거는 `id` 로 한다.
- `tickers` 는 `default_factory=list` 라 인스턴스마다 새 리스트다.
- `collected_at` 은 인스턴스 생성 시각이며, `model_validate_json` 으로 복원할 때 값이 있으면 그 값을 쓴다.

### `Disclosure` — `schemas.py:73-87`

- `category` 필드가 없다(뉴스와 다른 점). `frame.to_dataframe` 에서 섞으면 그 열이 NaN 이다.
- `is_correction` 은 저장된 값일 뿐 `title` 과 동기화되지 않는다 — 소비자가 `title` 을 바꾸거나 직접 만들면 어긋날 수 있다.

### `DisclosureDocument` — `schemas.py:90-96`

- 모두 필수 문자열. `text` 는 `DartScraper._html_to_text` 가 만든다.

### `Company` — `schemas.py:99-108`

- frozen. pydantic v2 가 필드 값으로 `__hash__`·`__eq__` 를 만든다. 다섯 필드가 모두 같아야 같은 회사다.
- `model_config` 를 `ConfigDict` 대신 일반 dict 로 썼다 — pydantic v2 가 받는 형식이다.

## 6. 오류·예외 모델

| 경로 | 언제 | 호출부가 보는 것 |
|---|---|---|
| `ZoneInfoNotFoundError` (`:9`) | tz 데이터가 없는 환경에서 import | `import krx_news_client` 자체가 실패 |
| `pydantic.ValidationError` | 필수 필드 누락, 타입 불일치(예: `source="foo"`) | 스크레이퍼 내부에서 나면 그 스크레이퍼 호출이 실패. 예: DART 행의 `corp_name` 이 `None` 이면 `company=None` 으로 `ValidationError` (`dart.py:448` 은 `item.get("corp_name", "")` 라 키가 있고 값이 `null` 일 때) |
| `frozen` 위반 | `company.name = …` | `ValidationError`(pydantic v2 의 frozen instance 오류) |

## 7. 리뷰 소견

### H-1 (High) — `tzdata` 의존성이 없어 Windows 기본 설치에서 import 가 실패할 수 있다

- 위치: `src/krx_news_client/models/schemas.py:9` (원인은 `pyproject.toml:27-32`)
- 문제: `ZoneInfo("Asia/Seoul")` 는 시스템 IANA 데이터나 `tzdata` 패키지가 필요하다. Windows 에는 시스템 데이터가 없어 Python 문서도 `tzdata` 설치를 안내한다. 기본 의존성(httpx, beautifulsoup4, lxml, pydantic)과 그 하위 의존성에는 `tzdata` 가 없다(pandas 2.x 는 `tzdata` 에 의존하므로 `[pandas]` extra 를 깔면 우연히 해결된다).
- 실패 시나리오: Windows 에서 `pip install krx-news-client` 또는 `uvx krx-news-client` 후 `krx-news` 실행 → `krx_news_client/__init__.py:3` → … → `schemas.py:9` 에서 `ZoneInfoNotFoundError: 'No time zone found with key Asia/Seoul'` 로 CLI·MCP·라이브러리 전체가 import 단계에서 죽는다. `doctor` 도 같은 import 를 거치므로 진단조차 못 한다. 이 레포는 Windows 사용자를 명시적으로 지원한다(`doctor.py:32-43` 의 PowerShell 안내, CHANGELOG Unreleased 의 cp949 수정).
- 제안:

```toml
# before (pyproject.toml)
dependencies = [
    "httpx>=0.27.0",
    "beautifulsoup4>=4.12.0",
    "lxml>=5.0.0",
    "pydantic>=2.0.0",
]
# after
dependencies = [
    "httpx>=0.27.0",
    "beautifulsoup4>=4.12.0",
    "lxml>=5.0.0",
    "pydantic>=2.0.0",
    "tzdata; sys_platform == 'win32'",
]
```

  재발 방지: CI 에 `windows-latest` 에서 기본 설치(extra 없이) 후 `python -c "import krx_news_client"` 를 도는 잡을 둔다.
- 확신도: PLAUSIBLE — 의존성 누락은 CONFIRMED(`pyproject.toml:27-32`), Windows 에서의 실패는 Python `zoneinfo` 문서 기준이며 이 저장소에서 실제 Windows 실행으로 재현하지는 않았다. 깨끗한 Windows venv 에서 `python -c "import zoneinfo; zoneinfo.ZoneInfo('Asia/Seoul')"` 한 줄로 확인할 수 있다.

### L-1 (Low) — 시각 필드가 naive datetime 을 막지 않는다

- 위치: `src/krx_news_client/models/schemas.py:64-65`, `src/krx_news_client/models/schemas.py:81-82`
- 문제: 라이브러리 스크레이퍼는 모두 tz-aware 값을 넣지만, 모델은 naive 를 그대로 받는다. 9시간 밀림 사고(86cc785)는 "naive 가 흘러나간 것"이 원인이었고, 그 방어가 스크레이퍼마다 흩어져 있다. 모델에서 한 번 막으면 새 소스나 소비자 코드가 같은 실수를 해도 경계에서 고쳐진다.
- 실패 시나리오: 소비자가 JSON 으로 저장했다 되읽는 코드에서 오프셋 없는 문자열(`"2026-11-26T19:49:41"`)을 `NewsArticle.model_validate_json` 으로 복원하면 naive 가 되고, `frame.to_dataframe` → `timestamptz` 적재에서 9시간 밀린다. 테스트도 naive 로 모델을 만든다(`tests/test_models.py:23`, `tests/test_examples.py:44`) — 지금 이것을 막는 장치가 없다는 증거다.
- 제안: naive 는 KST 로 간주한다(토스·네이버 `since` 와 같은 관례). 기존 테스트는 그대로 통과한다.

```python
# before
published_at: datetime
collected_at: datetime = Field(default_factory=_now_kst)
# after
from typing import Annotated
from pydantic import AfterValidator

def _as_kst(value: datetime) -> datetime:
    return value.replace(tzinfo=KST) if value.tzinfo is None else value

KstDatetime = Annotated[datetime, AfterValidator(_as_kst)]

published_at: KstDatetime
collected_at: KstDatetime = Field(default_factory=_now_kst)
```

- 확신도: CONFIRMED (검증기가 없다는 사실). 위험은 소비자 경로에 한정된다.

### Nit

- `src/krx_news_client/models/schemas.py:47` — `NewsCategory.ANALYSIS`·`DISCLOSURE`(`:43`)는 src 의 어떤 스크레이퍼도 만들지 않는다. 공개 enum 이라 지울 필요는 없지만 docstring 에 "예약"이라고 적어 두면 혼동이 준다. CONFIRMED (이번에 읽은 스크레이퍼 다섯 개 기준).
- `src/krx_news_client/models/schemas.py:87` — `is_correction` 은 생성 시 넣은 값이라 `title` 과 어긋날 수 있다. 계산 필드(`@computed_field`)로 바꾸면 항상 일치하지만, scalp-it 등 소비자가 이 필드를 저장·비교하므로 동작 변경 전에 확인이 필요하다. CONFIRMED.

### 확인했고 문제없는 것

- `_now_kst` 가 tz-aware(`:22`) — `collected_at` 이 naive 로 나가지 않는다.
- `is_correction` 이 `None`·공백을 안전하게 처리한다(`:31`).
- `Company` frozen → 해시 가능 → `queries.py:110` 의 중복 제거가 동작한다.
- `NewsSource` 값이 `id` 접두·dedup 키와 일치한다.
- 의도된 설계: 정정 판정이 제목 접두만 본다(`rm`·제목 뒤 `(정정)` 무시) — scalp-it 이 고정해 둔 정의다.

## 8. 테스트 커버리지

| 동작 | 테스트 |
|---|---|
| `NewsArticle` 생성·기본값·JSON 왕복 | `tests/test_models.py::TestNewsArticle::test_create_article`, `::test_article_defaults`, `::test_article_serialization` |
| `Disclosure` 생성 | `tests/test_models.py::TestDisclosure::test_create_disclosure` |
| `is_correction` 네 표시·평문·빈 문자열 | `tests/test_dart_extras.py::TestIsCorrection::test_markers`, `::test_plain_title` |
| `Disclosure` 의 DART 필드(`rcept_no`·`corp_code`·`corp_cls`·`rm`·`is_correction`) | `tests/test_dart_extras.py::TestDisclosureFields::test_scrape_disclosures_keeps_dart_identifiers` |
| `Company` 필드·동등성 | `tests/test_companies.py::test_fetch_companies_keeps_listed_only` |
| `published_at` KST 오프셋(소스별) | `tests/test_scrapers.py::TestTossScraper::test_parse_item`, `::test_parse_date_treats_naive_as_kst`, `tests/test_news_sources.py::TestYonhap::test_parses_recorded_feed`, `tests/test_toss_endpoints.py::TestArticleDetail::test_parses_detail` |
| DataFrame 에서 KST 유지 | `tests/test_frame.py::test_timestamps_stay_kst_aware` |

테스트가 없는 분기:

1. `collected_at` 기본값이 tz-aware 인지(`_now_kst`) — 한 줄 단언으로 86cc785 류 회귀를 막을 수 있다.
2. naive `published_at` 을 넣었을 때의 동작(L-1 을 고치면 KST 로 바뀌는지).
3. `Company` frozen(대입 시 오류)과 해시 동작.
4. Windows 기본 설치에서의 import(H-1) — CI 매트릭스.
