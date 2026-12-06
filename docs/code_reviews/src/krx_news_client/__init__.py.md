# src/krx_news_client/__init__.py

기준 커밋: ed3ccab

## 1. 역할

패키지 `krx_news_client` 의 공개 API 표면이다. 하위 모듈에 흩어진 모델·스크레이퍼·예외·동기 함수·도구를 한 이름공간으로 다시 내보내 `from krx_news_client import get_news, DartScraper` 처럼 쓰게 한다. 자체 로직은 없고 import 와 `__all__` 만 있다(__init__.py:1-79). 모듈 독스트링은 "krx-news-client — 한국 주식시장 뉴스/공시 수집 클라이언트 라이브러리."(__init__.py:1).

### 누가 쓰나

- 라이브러리 사용자 전부. README 빠른 시작이 `from krx_news_client import get_news`(README.md:37), DataFrame 예가 `from krx_news_client import get_disclosures, to_dataframe`(README.md:64).
- 콘솔 스크립트(`krx_news_client.cli:main`, `krx_news_client.mcp_server:main`, pyproject.toml:35-38)도 하위 모듈을 import 하는 순간 이 파일이 먼저 실행된다(파이썬은 하위 모듈보다 부모 패키지를 먼저 초기화한다). 그래서 CLI·MCP 서버의 시작 비용에 이 파일이 끌어오는 모든 모듈이 포함된다.
- 테스트: test_cli_mcp.py:13, test_companies.py:15-22, test_easy.py:11-18, test_frame.py:17-25, test_news_sources.py:19-31, test_readme_gallery.py:16, conftest.py:15.

### 무엇을 import 하나 (전부 최상위)

| 줄 | 출처 모듈 | 가져오는 이름 |
|---|---|---|
| __init__.py:3 | `krx_news_client.companies` | `CompanyDirectory` |
| __init__.py:4 | `krx_news_client.dedup` | `Deduplicator` |
| __init__.py:5-11 | `krx_news_client.easy` | `find_company`, `get_disclosures`, `get_news`, `read_disclosure`, `search_news` |
| __init__.py:12 | `krx_news_client.frame` | `to_dataframe` |
| __init__.py:13-22 | `krx_news_client.models.schemas` | `KST`, `Company`, `Disclosure`, `DisclosureDocument`, `NewsArticle`, `NewsCategory`, `NewsSource`, `is_correction` |
| __init__.py:23 | `krx_news_client.redact` | `SecretMaskingFilter`, `mask_secrets` |
| __init__.py:24 | `krx_news_client.scrapers.base` | `BaseScraper` |
| __init__.py:25-30 | `krx_news_client.scrapers.dart` | `DartAPIError`, `DartQuotaExceededError`, `DartScraper`, `quarter_ranges` |
| __init__.py:31-35 | `krx_news_client.scrapers.naver` | `NaverAPIError`, `NaverKeyMissingError`, `NaverNewsScraper` |
| __init__.py:36-42 | `krx_news_client.scrapers.toss` | `TossBlockedError`, `TossResponseError`, `TossScraper`, `news_id_from_url`, `normalize_stock_code` |
| __init__.py:43 | `krx_news_client.scrapers.yonhap` | `YonhapFeedError`, `YonhapScraper` |

지연 import 는 없다. 선택 의존성은 여기서 읽지 않는다: `pandas` 는 `to_dataframe` 안에서(frame.py:34-39), `mcp` 는 `mcp_server.build_server` 안에서(mcp_server.py:51-58)만 import 된다. 따라서 `import krx_news_client` 는 기본 의존성(`httpx`·`beautifulsoup4`·`lxml`·`pydantic`, pyproject.toml:27-32)만으로 성공한다.

`easy` 가 `queries` 를 import 하므로(easy.py:19) `queries` 모듈도 함께 로드되지만 그 이름들은 여기서 다시 내보내지 않는다.

## 2. 공개 인터페이스 (`__all__`, __init__.py:45-79)

33개 이름. 모든 import 이름이 `__all__` 에 있고, `__all__` 의 모든 이름이 import 되어 있다(양방향 일치, 수작업 대조).

### 동기 함수 (easy.py — `await` 없이 쓰는 입구)

| 이름 | 정의 | 한 줄 설명 |
|---|---|---|
| `get_news` | easy.py:42-67 | 연합뉴스 섹션 RSS 최신 기사. 키 없음. `strict=True` 로 피드 실패를 예외로 올림 |
| `search_news` | easy.py:70-92 | 네이버 뉴스 검색. `NAVER_CLIENT_ID`·`SECRET` 필요. `NaverNewsScraper.search_news`(비동기 메서드)와 이름이 같지만 별개 |
| `get_disclosures` | easy.py:95-130 | 최근 DART 공시(`queries.recent_disclosures`). `DART_API_KEY` 또는 `api_key` |
| `read_disclosure` | easy.py:133-143 | 공시 원문 텍스트(`queries.disclosure_text`). MCP 도구 `read_disclosure`(mcp_server.py:131)와 이름이 같지만 별개 |
| `find_company` | easy.py:146-157 | 종목코드·DART 회사명 → `Company` |

이미 이벤트 루프가 도는 곳(Jupyter)에서는 별도 스레드의 새 루프에서 돈다(easy.py:29-35).

### 데이터프레임

| 이름 | 정의 | 설명 |
|---|---|---|
| `to_dataframe` | frame.py:28-45 | 모델 목록 → pandas DataFrame. pandas 없으면 설치 안내가 담긴 `ImportError` |

### 모델·열거형·도우미 (models/schemas.py)

| 이름 | 정의 | 설명 |
|---|---|---|
| `KST` | schemas.py:9 | `ZoneInfo("Asia/Seoul")` |
| `NewsArticle` | schemas.py:51-70 | 기사 모델 |
| `Disclosure` | schemas.py:73-87 | 공시 모델 |
| `DisclosureDocument` | schemas.py:90-96 | 공시 원문 파일 하나 |
| `Company` | schemas.py:99-108 | 상장사(불변 모델) |
| `NewsSource` | schemas.py:35-39 | `dart`·`naver`·`toss`·`yonhap` |
| `NewsCategory` | schemas.py:42-48 | `disclosure`·`market`·`stock`·`economy`·`analysis`·`breaking` |
| `is_correction` | schemas.py:25-32 | 제목이 정정·첨부 표시로 시작하는가 |

### 스크레이퍼 (비동기 클래스)

| 이름 | 정의 | 설명 |
|---|---|---|
| `BaseScraper` | scrapers/base.py:61 | 공통 HTTP·재시도·스로틀 추상 클래스 |
| `DartScraper` | scrapers/dart.py:131 | DART Open API(엄격 `search_disclosures*`·관용 `scrape_disclosures`·`fetch_document`·`fetch_companies`) |
| `NaverNewsScraper` | scrapers/naver.py:89 | 네이버 검색 API(뉴스) |
| `YonhapScraper` | scrapers/yonhap.py:79 | 연합뉴스 RSS |
| `TossScraper` | scrapers/toss.py:161 | 토스 비공식 API. 2026-10-30 무렵부터 차단되어 `TossBlockedError` 를 올린다(우회하지 않는 것이 설계) |

### 예외

| 이름 | 정의 | 부모 |
|---|---|---|
| `DartAPIError` | scrapers/dart.py:56 | `Exception` |
| `DartQuotaExceededError` | scrapers/dart.py:46 | `Exception` |
| `NaverAPIError` | scrapers/naver.py:58 | `RuntimeError` |
| `NaverKeyMissingError` | scrapers/naver.py:68 | `ValueError` |
| `TossResponseError` | scrapers/toss.py:63 | `ValueError` |
| `TossBlockedError` | scrapers/toss.py:83 | `TossResponseError` |
| `YonhapFeedError` | scrapers/yonhap.py:53 | `ValueError` |

예외 계층이 일정하지 않다는 점(어떤 것은 `ValueError`, 어떤 것은 `RuntimeError`·`Exception`)은 호출자의 `except` 순서에 영향을 준다. 예: CLI 는 `ValueError` 절을 먼저 두어 `YonhapFeedError` 가 그 절에 잡힌다(cli.py:403, cli.py:406).

### 그 밖의 도구

| 이름 | 정의 | 설명 |
|---|---|---|
| `CompanyDirectory` | companies.py:62 | 상장사 목록에서 코드·이름으로 찾기 |
| `Deduplicator` | dedup.py:27 | 폴링용 "처음 본 것만" |
| `SecretMaskingFilter` | redact.py:72 | 로그 레코드의 `crtfc_key` 값을 가리는 `logging.Filter` |
| `mask_secrets` | redact.py:40-42 | 문자열의 `crtfc_key=...` 를 `***` 로 |
| `quarter_ranges` | scrapers/dart.py:73-86 | 기간을 달력 3개월 이하 구간으로 쪼갬 |
| `news_id_from_url` | scrapers/toss.py:120-126 | 토스 기사 URL → newsId |
| `normalize_stock_code` | scrapers/toss.py:129-138 | `A005930` → `005930` |

### 내보내지 않는 것(하위 모듈 경로로만 쓸 수 있음)

- `queries.recent_disclosures`·`disclosure_text`·`disclosure_row`·`ticker_codes`·`stock_code`·`MARKETS`·`MAX_*` — CLI·MCP 공통 조각(queries.py:1-5 가 "라이브러리 사용자도 그대로 쓸 수 있다"고 적지만 최상위에서는 안 보인다).
- `companies.load_companies`·`clear_cache`·`check_ticker`·`looks_like_code`.
- `scrapers.yonhap.FEEDS`·`extract_tickers`, `scrapers.naver.clean_text`, `scrapers.dart.parse_corp_code_xml`.
- `redact.install_log_masking`·`scrub_exception`.
- `cli`·`doctor`·`mcp_server` 모듈 전체.
- 패키지 버전 문자열(`__version__` 없음).

## 3. 데이터 흐름

이 파일에는 런타임 데이터 흐름이 없다. 흐름은 import 순서뿐이다:

```mermaid
flowchart LR
    I[import krx_news_client] --> C[companies]
    C --> S[models.schemas]
    C --> D[scrapers.dart]
    D --> R[redact]
    D --> B[scrapers.base]
    C --> T[scrapers.toss]
    I --> DD[dedup]
    I --> E[easy]
    E --> Q[queries]
    E --> N[scrapers.naver]
    N --> Y[scrapers.yonhap]
    E --> Y
    I --> F[frame]
    I --> R
```

부작용:

- 모듈 수준 객체만 만든다: `KST`(schemas.py:9), 연합뉴스 XML 파서(yonhap.py:50), 정규식들, 회사 목록 캐시 빈 dict(companies.py:28).
- **로깅 설정을 바꾸지 않는다.** 키 마스킹 필터는 `DartScraper` 를 만들 때 처음 건다(dart.py:153-156 주석 "import 시가 아니라 여기서 -- 라이브러리를 import 만 한 코드의 로깅을 바꾸지 않는다").
- 네트워크·파일 접근 없음.
- 환경변수를 읽지 않는다(각 `from_env` 가 호출 시점에 읽는다).

## 4. 함수·클래스별 상세

이 파일에는 함수·클래스 정의가 없다. 줄별로:

- __init__.py:1 — 독스트링.
- __init__.py:3-43 — 재수출 import(1절 표).
- __init__.py:45-79 — `__all__`. 알파벳 순이 아니라 대략 대문자(클래스·상수) → 소문자(함수) 묶음이고, `YonhapFeedError`·`YonhapScraper` 가 소문자 함수들 사이(__init__.py:71-72)에 들어가 있다. `from krx_news_client import *` 와 문서 도구의 공개 이름 판정에 쓰인다.

타입 힌트 배포: 패키지에 빈 `py.typed` 표지 파일이 있어(src/krx_news_client/py.typed) 타입 검사기가 이 재수출을 공개 API 로 인식한다. `__all__` 에 이름이 있으므로 `mypy --strict` 의 "implicit re-export" 경고도 없다.

## 5. 오류·예외 모델

- import 실패 경로: 기본 의존성(`httpx`·`bs4`·`lxml`·`pydantic`) 중 하나가 없으면 해당 하위 모듈 import 가 `ModuleNotFoundError` 로 실패하고 패키지 전체를 쓸 수 없다. 선택 의존성(`pandas`·`mcp`)이 없어도 import 는 성공한다.
- `requires-python = ">=3.11"`(pyproject.toml:7): `enum.StrEnum`(schemas.py:4)이 3.11 에 생겼으므로 3.10 에서는 `ImportError` 로 실패한다. 설치 메타데이터가 이를 막는다.
- 이 파일 자체가 올리는 예외는 없다.

## 6. 리뷰 소견

### I1. Nit — `__version__` 이 없고, 버전 조회가 CLI 의 비공개 함수에 있다

- 위치: __init__.py 전체(정의 없음), cli.py:59-65, doctor.py:46-49, mcp_server.py:60, mcp_server.py:166
- 문제: 사용자가 흔히 쓰는 `krx_news_client.__version__` 이 `AttributeError` 다. 패키지 안에서도 버전이 필요한 doctor·mcp_server 가 `cli._version` 이라는 비공개 함수를 import 한다. 그래서 MCP 서버는 버전 하나를 얻으려고 cli.py 를 통째로 읽고(→ doctor·연합뉴스·네이버 모듈), doctor 는 순환 import 를 피하려고 함수 안에서 import 한다.
- 수정 제안:

  ```python
  # after (__init__.py 맨 위)
  from importlib.metadata import PackageNotFoundError, version as _pkg_version

  try:
      __version__ = _pkg_version("krx-news-client")
  except PackageNotFoundError:  # 소스 트리에서 바로 돌릴 때
      __version__ = "0+unknown"
  ```
  그리고 cli·doctor·mcp_server 는 `from krx_news_client import __version__` 을 쓴다. `__all__` 에 넣을지는 취향이다.
- 확신도: CONFIRMED.

### I2. Nit — 최상위 이름 일부가 다른 계층의 이름과 겹쳐 문서에서 헷갈린다

- 위치: __init__.py:9-10
- 문제: 최상위 `read_disclosure`(동기, easy.py:133)와 MCP 도구 `read_disclosure`(mcp_server.py:131), 최상위 `search_news`(동기, easy.py:70)와 `NaverNewsScraper.search_news`(비동기 메서드, naver.py:163)가 이름이 같고 반환·예외가 조금씩 다르다(예: 동기 `search_news` 는 항상 `NaverNewsScraper.from_env()` 를 써서 키를 인자로 받지 않는다, easy.py:89). 동작 결함은 아니다.
- 수정 제안: 가이드·독스트링에서 "동기 입구"와 "비동기 메서드"를 명시적으로 구분해 적는다. 이름을 바꾸면 공개 API 가 깨지므로 바꾸지 않는다.
- 확신도: CONFIRMED(이름 중복). 영향은 문서 수준.

### I3. Nit — `python -m krx_news_client` 가 동작하지 않는다

- 위치: 패키지에 `__main__.py` 가 없다(`src/krx_news_client/__main__.py` 부재)
- 문제: `uvx krx-news-client`·`krx-news` 는 되지만, 콘솔 스크립트가 PATH 에 없는 환경(예: Windows 에서 `pip install --user` 후 Scripts 폴더가 PATH 밖)에서 흔히 쓰는 `python -m krx_news_client` 는 "is a package and cannot be directly executed" 로 실패한다. `python -m krx_news_client.cli` 는 된다(cli.py:412-413).
- 수정 제안:

  ```python
  # src/krx_news_client/__main__.py (새 파일)
  import sys

  from krx_news_client.cli import main

  sys.exit(main())
  ```
- 확신도: CONFIRMED.

### I4. Nit — `__all__` 이 정렬되어 있지 않다

- 위치: __init__.py:45-79 (특히 __init__.py:71-72)
- 문제: 대문자 묶음 뒤에 `is_correction` 등 소문자 이름이 오다가 `YonhapFeedError`·`YonhapScraper` 가 다시 끼어 있다. 이름을 더하거나 뺄 때 누락·중복을 눈으로 찾기 어렵다. ruff 의 `RUF022`(정렬된 `__all__`)는 선택되어 있지 않다(pyproject.toml:74-75).
- 수정 제안: 정렬하고 `RUF022` 를 켜거나, 아래 테스트로 import 목록과 `__all__` 의 일치를 고정한다.
- 확신도: CONFIRMED.

### 점검했고 문제없던 것

- import 이름과 `__all__` 이 정확히 일치한다(33개).
- 선택 의존성을 최상위에서 import 하지 않아 기본 설치로 import 가 성공한다.
- import 시 로깅·환경·네트워크 부작용이 없다.
- 순환 import 가 문제를 일으키지 않는다: 하위 모듈들은 패키지 최상위의 재수출 이름(`krx_news_client.DartScraper` 등)을 쓰지 않고 `krx_news_client.<모듈>` 경로에서 가져온다. 예외 하나는 easy.py:19 의 `from krx_news_client import queries` 인데, 이는 재수출 이름이 아니라 **하위 모듈** import 라서 패키지가 초기화 도중(__init__.py:5 실행 중)이어도 import 시스템이 `krx_news_client.queries` 를 로드해 준다. 순서를 바꿔도 깨지지 않지만, `queries` 를 이 파일에서 재수출하는 이름으로 바꾸면(예: `__init__` 에 `queries = ...` 를 정의) 초기화 순서에 의존하게 되니 피한다. doctor ↔ cli 의 상호 참조는 함수 안 import 로 끊겨 있다(doctor.py:47).
- `py.typed` 가 있어 재수출 이름의 타입이 사용자에게 전달된다.
- 토스 관련 이름(`TossScraper` 등)을 계속 내보내는 것은 하위 호환과 "차단을 예외로 알리는" 설계에 맞다.

## 7. 테스트 커버리지

| 테스트 | 덮는 동작 |
|---|---|
| tests/test_easy.py (전체) | `get_news`·`get_disclosures`·`read_disclosure`·`search_news` 최상위 import 와 동작 (test_easy.py:11-18) |
| tests/test_companies.py (전체) | `Company`·`CompanyDirectory`·`DartAPIError`·`DartScraper`·`find_company`·`get_disclosures` (test_companies.py:15-22) |
| tests/test_frame.py (전체) | `KST`·`Company`·`Disclosure`·`NewsArticle`·`NewsCategory`·`NewsSource`·`to_dataframe` (test_frame.py:17-25) |
| tests/test_news_sources.py (전체) | `KST`·`NaverAPIError`·`NaverKeyMissingError`·`NaverNewsScraper`·`NewsCategory`·`NewsSource`·`TossBlockedError`·`TossResponseError`·`TossScraper`·`YonhapFeedError`·`YonhapScraper` (test_news_sources.py:19-31) |
| tests/test_cli_mcp.py | `DartScraper`·`Deduplicator`·`YonhapScraper` (test_cli_mcp.py:13) |
| tests/test_readme_gallery.py::test_quick_start_runs, ::test_readme_dataframe_snippet_runs | README 의 `from krx_news_client import ...` 줄이 실제로 import 되고 실행됨 |

간접적으로만(또는 전혀) 덮이지 않는 최상위 이름: `BaseScraper`·`DisclosureDocument`·`DartQuotaExceededError`·`SecretMaskingFilter`·`mask_secrets`·`quarter_ranges`·`news_id_from_url`·`normalize_stock_code`·`is_correction` 은 하위 모듈 경로로 import 하는 테스트가 있을 수 있으나, 최상위 경로 import 는 이 문서가 확인한 테스트 파일들에서는 보이지 않았다(테스트 디렉터리 전체 목록은 이번 검토에서 열람하지 못했다).

넣을 가치가 있는 테스트:

```python
# tests/test_public_api.py
import krx_news_client


def test_all_names_import_and_match():
    for name in krx_news_client.__all__:
        assert getattr(krx_news_client, name) is not None, name
    assert len(set(krx_news_client.__all__)) == len(krx_news_client.__all__)


def test_import_does_not_pull_optional_deps():
    import subprocess, sys
    code = ("import sys, krx_news_client; "
            "assert 'pandas' not in sys.modules and 'mcp' not in sys.modules")
    subprocess.run([sys.executable, "-c", code], check=True)


def test_import_does_not_touch_logging():
    import subprocess, sys
    code = ("import logging, krx_news_client; "
            "assert not logging.getLogger('httpx').filters")
    subprocess.run([sys.executable, "-c", code], check=True)
```
