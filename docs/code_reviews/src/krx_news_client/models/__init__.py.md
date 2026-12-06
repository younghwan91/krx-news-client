# src/krx_news_client/models/__init__.py

기준 커밋: ed3ccab

## 2. 역할

`krx_news_client.models` 를 일반 패키지(regular package)로 만드는 표지 파일이다. 내용이 없는 0바이트 파일이다(줄이 하나도 없어 `path:line` 으로 가리킬 코드가 없다). git 객체도 빈 blob(`e69de29…`)이다 — `src/krx_news_client/scrapers/__init__.py`·`tests/__init__.py`·`src/krx_news_client/py.typed` 와 같은 객체다.

이 파일이 있어서:
- `krx_news_client.models.schemas` 를 점 경로로 import 할 수 있다. 파일이 없어도 Python 3.3+ 의 네임스페이스 패키지로 import 는 되지만, 그 경우 같은 이름의 디렉터리가 `sys.path` 의 다른 위치에 있으면 합쳐지는 등 동작이 달라지고, 일부 패키징 도구가 하위 패키지를 빠뜨릴 수 있다.
- hatchling 빌드(`pyproject.toml:67-68`, `packages = ["src/krx_news_client"]`)가 `models/` 를 일반 하위 패키지로 휠에 넣는다.

### 이 패키지를 import 하는 곳

이 파일 자체에서 가져오는 이름은 없다. 아래는 모두 `krx_news_client.models.schemas` 를 가져오며, 그 과정에서 이 `__init__.py` 가 먼저(빈 채로) 실행된다.

| 호출부 |
|---|
| `src/krx_news_client/__init__.py:13` |
| `src/krx_news_client/scrapers/base.py:13` |
| `src/krx_news_client/scrapers/dart.py:16` |
| `src/krx_news_client/scrapers/toss.py:12` |
| `src/krx_news_client/scrapers/naver.py:34` |
| `src/krx_news_client/scrapers/yonhap.py:29` |
| `src/krx_news_client/companies.py:21` |
| `src/krx_news_client/queries.py:13` |
| `src/krx_news_client/dedup.py:15` |
| `src/krx_news_client/easy.py:21` |
| `src/krx_news_client/cli.py:30` |
| `src/krx_news_client/doctor.py:21` |
| `tests/test_models.py:5` |

### 이 파일이 import 하는 것

없다.

## 3. 공개 인터페이스

없다. `krx_news_client.models` 네임스페이스에는 하위 모듈 `schemas` 만 있다(import 된 뒤 속성으로 붙는다).

| 이름 | 종류 | 시그니처 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| (없음) | — | — | — | — | `from krx_news_client.models import NewsArticle` 는 `ImportError` 다. 모델은 `krx_news_client.models.schemas` 또는 최상위 `krx_news_client` 에서 가져온다(`src/krx_news_client/__init__.py:13-22`) |

## 4. 데이터 흐름

실행되는 코드가 없다. import 순서만 있다.

```mermaid
sequenceDiagram
    participant U as import krx_news_client
    participant P as krx_news_client/__init__.py
    participant M as models/__init__.py (빈 파일)
    participant S as models/schemas.py
    U->>P: 실행
    P->>P: companies → models.schemas … (src/krx_news_client/__init__.py:3)
    P->>M: 패키지 초기화(아무것도 하지 않음)
    M-->>P: 빈 모듈 객체
    P->>S: schemas 실행 — KST = ZoneInfo("Asia/Seoul") 등
```

`krx_news_client/__init__.py:3` 의 첫 import(`companies`)가 `models.schemas` 를 끌어오므로, 이 빈 파일은 사실상 패키지 import 의 첫 단계에서 실행된다. 여기서 실패할 일은 없고, 그다음 `schemas.py:9` 의 `ZoneInfo` 생성이 실패 지점이 될 수 있다(`schemas.py.md` 7절 H-1).

## 5. 함수·클래스별 상세

함수·클래스·상수가 없다.

## 6. 오류·예외 모델

이 파일은 예외를 내지 않는다. 사용자가 보는 오류는 `from krx_news_client.models import <모델>` 을 시도했을 때의 `ImportError: cannot import name '<모델>' from 'krx_news_client.models'` 뿐이다.

## 7. 리뷰 소견

### Nit — `models` 패키지에서 모델을 다시 내보내지 않는다

- 위치: `src/krx_news_client/models/__init__.py` (빈 파일)
- 문제: 하위 패키지 이름만 보면 `from krx_news_client.models import Disclosure` 가 될 것 같지만 되지 않는다. 문서·README 가 최상위 import(`from krx_news_client import Disclosure`)를 안내하므로 실제 혼선은 작다.
- 실패 시나리오: 사용자가 `from krx_news_client.models import NewsArticle` → `ImportError`. 오류 메시지가 대안을 알려 주지 않는다.
- 제안: 다시 내보내거나, 지금처럼 두되 이 파일에 한 줄 docstring 으로 "모델은 `krx_news_client` 최상위에서 import" 를 적는다.

```python
# before
(빈 파일)
# after
"""모델 정의는 ``schemas`` 에 있다. 공개 import 경로는 ``krx_news_client`` 최상위다."""
from krx_news_client.models.schemas import (  # noqa: F401
    KST, Company, Disclosure, DisclosureDocument, NewsArticle, NewsCategory, NewsSource,
    is_correction,
)
```

  다시 내보낼 경우 순환 import 위험은 없다(`schemas.py` 는 라이브러리 내부 모듈을 import 하지 않는다, `schemas.py:3-7`).
- 확신도: CONFIRMED.

### 확인했고 문제없는 것

- 빈 표지 파일로서 할 일(일반 패키지화, 휠 포함)을 한다.
- 부작용이 없어 import 순서·순환 import 에 영향을 주지 않는다.

## 8. 테스트 커버리지

직접 테스트하는 것은 없다. `krx_news_client.models.schemas` 를 import 하는 모든 테스트(예: `tests/test_models.py`, 그리고 패키지를 import 하는 모든 테스트 파일)가 이 파일이 정상 동작함을 간접적으로 보인다. 휠에 `models/` 가 포함되는지는 테스트가 없다 — 빌드 산출물(`python -m build` 후 `unzip -l`)로 확인할 수 있으나 실익은 작다.
