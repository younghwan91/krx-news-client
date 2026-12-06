# src/krx_news_client/scrapers/__init__.py

기준 커밋: ed3ccab

> 이 파일은 **0바이트**다(줄이 하나도 없다). 그래서 이 문서의 줄 번호 인용은 모두 이 파일을 쓰는 쪽의 것이다.

## 2. 역할

`krx_news_client.scrapers` 를 **일반 패키지**(regular package)로 만드는 표지 파일이다. 코드·docstring·`__all__`·재노출이 없다.

- 하위 모듈 다섯 개를 담는다(최상위 `__init__.py` 가 import 하는 것 기준): `base`(`BaseScraper`), `dart`(`DartScraper`), `toss`(`TossScraper`), `yonhap`(`YonhapScraper`), `naver`(`NaverNewsScraper`). 앞의 하나는 기반 클래스, 뒤의 넷이 소스 스크레이퍼다.
- 공개 API 는 이 패키지가 아니라 최상위 `krx_news_client/__init__.py` 가 재노출한다(`src/krx_news_client/__init__.py:24-43`, `__all__` 은 `__init__.py:45-79`). 즉 사용자는 `from krx_news_client import DartScraper` 로 쓰고, `from krx_news_client.scrapers import DartScraper` 는 **동작하지 않는다**(`ImportError: cannot import name 'DartScraper' from 'krx_news_client.scrapers'`). 하위 모듈 경로(`from krx_news_client.scrapers.dart import DartScraper`)는 동작한다.

### 이 패키지를 거치는 import(이 파일이 실행되는 곳)

`krx_news_client.scrapers.<모듈>` 을 import 할 때마다 파이썬은 먼저 이 파일을 실행한다(내용이 없으므로 아무 일도 하지 않는다).

| 위치 | import |
|---|---|
| `src/krx_news_client/__init__.py:24` | `from krx_news_client.scrapers.base import BaseScraper` |
| `src/krx_news_client/__init__.py:25-30` | `…scrapers.dart import DartAPIError, DartQuotaExceededError, DartScraper, quarter_ranges` |
| `src/krx_news_client/__init__.py:31-35` | `…scrapers.naver import NaverAPIError, NaverKeyMissingError, NaverNewsScraper` |
| `src/krx_news_client/__init__.py:36-42` | `…scrapers.toss import TossBlockedError, TossResponseError, TossScraper, news_id_from_url, normalize_stock_code` |
| `src/krx_news_client/__init__.py:43` | `…scrapers.yonhap import YonhapFeedError, YonhapScraper` |
| `src/krx_news_client/companies.py:22-23` | `…scrapers.dart import DartScraper, parse_corp_code_xml`; `…scrapers.toss import normalize_stock_code` |
| `src/krx_news_client/queries.py:14-15` | `…scrapers.dart import DartScraper`; `…scrapers.toss import normalize_stock_code` |
| `src/krx_news_client/easy.py:22-24` | `…scrapers.dart`, `…scrapers.naver`, `…scrapers.yonhap` |
| `src/krx_news_client/cli.py:41-43` | `…scrapers.dart`, `…scrapers.naver`, `…scrapers.yonhap` |
| `src/krx_news_client/doctor.py:22-24` | `…scrapers.dart`, `…scrapers.naver`, `…scrapers.yonhap` |
| `src/krx_news_client/mcp_server.py:30` | `…scrapers.dart import DartAPIError, DartQuotaExceededError, DartScraper` |
| 패키지 안 | `scrapers/dart.py:26`, `scrapers/toss.py:13`, `scrapers/yonhap.py:30`(→ `base`); `scrapers/naver.py:35-36`(→ `base`, `yonhap`) |
| tests | `tests/conftest.py:16`, `tests/test_scrapers.py:8-10`, `tests/test_cli_mcp.py:16`, `tests/test_news_sources.py:32`, `tests/test_doctor.py:86` |

하위 모듈끼리의 의존: `dart`·`toss`·`yonhap` → `base`; `naver` → `base`, `yonhap`(`extract_tickers`, `naver.py:36`). 순환은 없다.

### 이 파일이 import 하는 것

없다.

## 3. 공개 인터페이스

| 이름 | 종류 | 시그니처 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| (없음) | — | — | — | — | `__all__` 이 없어 `from krx_news_client.scrapers import *` 는 이미 import 된 하위 모듈 이름 외에는 아무것도 가져오지 않는다 |

패키지 객체에 붙는 속성은 하위 모듈이 import 될 때 파이썬이 자동으로 다는 것(`krx_news_client.scrapers.dart` 등)뿐이다. 최상위 `krx_news_client/__init__.py` 가 네 모듈을 모두 import 하므로(`__init__.py:24-43`), `import krx_news_client` 뒤에는 `krx_news_client.scrapers.dart` 같은 속성 접근이 된다.

## 4. 데이터 흐름

이 파일 자체에는 데이터 흐름이 없다. import 흐름만 있다.

```mermaid
flowchart LR
    U[사용자 코드<br/>import krx_news_client] --> P[krx_news_client/__init__.py]
    P --> S[scrapers/__init__.py<br/>빈 파일]
    S --> B[scrapers/base.py]
    P --> D[scrapers/dart.py] --> B
    P --> N[scrapers/naver.py] --> B
    N --> Y
    P --> T[scrapers/toss.py] --> B
    P --> Y[scrapers/yonhap.py] --> B
```

결과적으로 `import krx_news_client` 한 줄이 네 스크레이퍼 모듈과 그 의존성(`httpx`, `bs4`, `lxml`, `pydantic`)을 모두 올린다. 이 패키지 `__init__` 이 비어 있다고 해서 지연 import 가 되는 것은 아니다 — 최상위 `__init__` 이 다 불러오기 때문이다.

## 5. 함수·클래스별 상세

함수·클래스가 없다.

비어 있어도 지워서는 안 되는 이유:

- 지우면 `krx_news_client.scrapers` 는 PEP 420 **암묵적 네임스페이스 패키지**가 된다. import 는 대개 그대로 되지만, 같은 이름의 디렉터리가 `sys.path` 의 다른 곳에 있으면 합쳐지는 등 의미가 달라지고, 정적 도구(mypy·pyright·ruff 의 패키지 판정, 테스트 수집)가 다르게 다룰 수 있다. 패키지는 `py.typed` 를 싣고(`CHANGELOG.md:138`) `Typing :: Typed` 분류자를 쓴다(`pyproject.toml:21`) — 일반 패키지로 두는 편이 타입 검사기 동작이 예측 가능하다.
- 휠 빌드는 hatchling 이 `src/krx_news_client` 디렉터리 전체를 담는다(`pyproject.toml:63-68`). 빈 파일도 휠에 들어간다.

## 6. 오류·예외 모델

이 파일은 예외를 내지 않는다. 이 패키지를 거치는 import 에서 나는 예외는 하위 모듈의 것이다(예: `lxml`·`bs4` 가 없으면 `scrapers/dart.py:13-14` 에서 `ModuleNotFoundError`).

`from krx_news_client.scrapers import DartScraper` 처럼 패키지에서 바로 이름을 가져오려 하면 `ImportError` 다(재노출이 없으므로).

## 7. 리뷰 소견

Critical·High·Medium·Low·Nit 수준의 소견이 없다.

점검했고 문제없는 것:

- 내용이 없으므로 import 시 부작용(로깅 설정, 네트워크, 환경변수 읽기)이 없다. 마스킹 필터 설치를 import 시점이 아니라 `DartScraper` 생성 시점에 두려는 방침(`scrapers/dart.py:153-156`)과 맞는다 — 여기에 재노출을 넣더라도 부작용 있는 코드는 넣지 말 것.
- 하위 모듈 사이에 순환 import 가 없다(`dart`·`toss`·`yonhap` → `base`, `naver` → `base`·`yonhap`).
- 공개 API 의 단일 출처가 최상위 `krx_news_client/__init__.py` 의 `__all__`(`__init__.py:45-79`)이라 이름을 두 곳에서 관리하지 않는다. 여기에 재노출을 더하면 두 목록이 어긋날 수 있다.
- 일반 패키지로 남아 있다(위 §5).

바꿀 때 참고: 이 패키지에서 바로 import 하게 하고 싶으면 하위 모듈 이름만 다시 노출하고(`from .dart import DartScraper` 등) `__all__` 을 최상위와 맞춰야 한다. 그러면 `import krx_news_client.scrapers` 만으로 네 모듈이 모두 올라온다는 점(import 비용)을 함께 감수해야 한다.

## 8. 테스트 커버리지

이 파일을 직접 겨냥한 테스트는 없다(검증할 동작이 없다). 간접적으로는 하위 모듈 경로를 쓰는 모든 테스트가 이 파일이 패키지 표지로 동작함을 확인한다:

- `tests/test_scrapers.py` — `from krx_news_client.scrapers.base import BaseScraper, make_article_id`(`tests/test_scrapers.py:8`), `…scrapers.dart`(`:9`), `…scrapers.toss`(`:10`).
- `tests/conftest.py:16`, `tests/test_cli_mcp.py:16`, `tests/test_news_sources.py:32`, `tests/test_doctor.py:86` — `from krx_news_client.scrapers.base import BaseScraper`.

추가할 만한 테스트: 없음. 굳이 고정하려면 "최상위 `__all__` 의 스크레이퍼 이름이 모두 `krx_news_client` 에서 import 된다"는 테스트가 이 파일보다 최상위 `__init__.py` 의 몫이다.
