# src/krx_news_client/frame.py

기준 커밋: ed3ccab

## 2. 역할

결과 목록(`NewsArticle`·`Disclosure`·`Company`)을 pandas `DataFrame` 으로 바꾼다(`src/krx_news_client/frame.py:1-5`). pandas 는 선택 설치(`krx-news-client[pandas]`, `pyproject.toml:51-53`)라 함수 안에서 늦게 import 한다. 시각 열(`published_at`·`collected_at`)은 KST tz 를 그대로 가진다 — naive 로 바꾸면 DB 의 `timestamptz` 에서 9시간 밀린다(`frame.py:3-4`, 86cc785 전례).

### 이 모듈을 부르는 곳

| 호출부 | 쓰는 이름 |
|---|---|
| `src/krx_news_client/__init__.py:12`, `:78` | `to_dataframe` 를 패키지 최상위로 공개 |
| `tests/test_frame.py:17-25` | `to_dataframe` |
| `tests/test_readme_gallery.py:91-98` | README 의 `to_dataframe` 조각 실행 |

src 안에서 이 모듈을 부르는 곳은 없다. CLI `--csv` 는 pandas 를 쓰지 않고 표준 `csv` 로 쓴다(`cli.py:125-134`).

### 이 모듈이 import 하는 것

- 표준: `collections.abc.Iterable`, `enum.Enum`, `typing.TYPE_CHECKING`·`Any` (`frame.py:9-11`)
- `pydantic.BaseModel` (`frame.py:13`) — 입력 타입 힌트
- `pandas` — 타입 검사 시에만 모듈 수준에서(`frame.py:15-16`), 실행 시에는 함수 안에서(`frame.py:34-39`)

`models.schemas` 를 import 하지 않는다. 어떤 pydantic 모델이든 `model_dump()` 가 되면 받는다.

## 3. 공개 인터페이스

| 이름 | 종류 | 시그니처 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| `LEAD_COLUMNS` | `tuple[str, ...]` 상수 (`frame.py:19`) | — | `("published_at", "source", "company", "ticker", "tickers", "title", "url")` | — | 있는 열만 이 순서로 앞에 둔다. 나머지는 모델 필드 순서 |
| `EMPTY_COLUMNS` | `tuple[str, ...]` 상수 (`frame.py:21`) | — | `("published_at", "source", "title", "url")` | — | 빈 입력일 때 만드는 열(뉴스·공시 공통 필드) |
| `_plain` | 비공개 함수 (`frame.py:24-25`) | `_plain(value: Any) -> Any` | `Enum` 이면 `.value`, 아니면 그대로 | 없음 | 최상위 값만 바꾼다 |
| `to_dataframe` | 함수 (`frame.py:28-45`) | `to_dataframe(items: Iterable[BaseModel]) -> pandas.DataFrame` | DataFrame | `ImportError`(pandas 없음), `AttributeError`(`model_dump` 없는 항목) | 넣은 순서를 지킨다 |

## 4. 데이터 흐름

```mermaid
flowchart TD
    I["items (Iterable[BaseModel])"] --> P{"import pandas (34-39)"}
    P -- 실패 --> X["ImportError: pip install 'krx-news-client[pandas]'"]
    P -- 성공 --> R["rows = [{k: _plain(v)} for item.model_dump()] (40)<br/>Enum → 문자열, datetime 은 tz 그대로"]
    R --> E{"rows 비었나 (41)"}
    E -- 예 --> D0["DataFrame(columns=EMPTY_COLUMNS) (42)"]
    E -- 아니오 --> C["columns = 모든 행의 키, 처음 본 순서 (43)"]
    C --> L["lead = LEAD_COLUMNS 중 있는 것 (44)"]
    L --> D1["DataFrame(rows, columns=lead + 나머지) (45)"]
```

- **입력 순서**: `rows` 는 `items` 순서 그대로이고 정렬하지 않는다(`tests/test_frame.py:62-66`).
- **열 순서**: 모든 행의 키를 처음 본 순서로 모아(`dict.fromkeys`, `:43`) `LEAD_COLUMNS` 에 있는 것을 앞에, 나머지를 뒤에 둔다(`:44-45`). 공시만 넣으면 `published_at, source, company, ticker, title, url, id, disclosure_type, collected_at, rcept_no, corp_code, corp_cls, rm, is_correction` 순이다(`tests/test_frame.py:47-51` 이 앞 6개를 확인). `Company` 만 넣으면 lead 열이 하나도 없어 모델 순서(`corp_code, name, stock_code, eng_name, modify_date`) 그대로다.
- **섞인 모델**: 뉴스와 공시를 섞으면 한쪽에만 있는 열은 다른 쪽 행에서 NaN 이다(`tests/test_frame.py:62-66`).
- **값 변환**: `model_dump()`(python 모드)는 `NewsSource`·`NewsCategory` 를 enum 멤버로 돌려준다. `_plain` 이 `.value` 로 바꿔 열이 순수 `str` 이 된다(`tests/test_frame.py:51` 의 `type(...) is str`). `tickers` 는 `list[str]` 그대로 object 열에 들어간다.
- **시간대**: `published_at`·`collected_at` 은 `datetime` 객체(라이브러리 산출물은 `ZoneInfo("Asia/Seoul")` tz) 그대로 넘어가고, pandas 가 `datetime64[ns, Asia/Seoul]` 열로 추론한다(`tests/test_frame.py:54-59`, `tests/test_readme_gallery.py:98`). 이 함수는 tz 를 바꾸지도 붙이지도 않는다 — 입력에 naive 값이나 서로 다른 tz 가 섞이면 그 상태가 그대로 반영된다(7절 L-1).
- **빈 입력**: 열 네 개(`EMPTY_COLUMNS`)만 있는 빈 DataFrame. dtype 은 object 이고 tz 정보가 없다(`tests/test_frame.py:69-71`).
- HTTP·파일 I/O 는 없다.

## 5. 함수·클래스별 상세

### `if TYPE_CHECKING: import pandas` — `frame.py:15-16`

- 타입 검사기만 pandas 를 본다. 실행 시에는 import 하지 않아 pandas 없이도 `import krx_news_client` 가 된다(`__init__.py:12` 가 이 모듈을 항상 import 한다). 반환 타입 주석 `pandas.DataFrame` 은 `from __future__ import annotations` (`:7`) 덕에 평가되지 않는다.

### `LEAD_COLUMNS`, `EMPTY_COLUMNS` — `frame.py:18-21`

- 3절 표 참고. `tickers` 와 `ticker` 가 둘 다 lead 에 있어, 뉴스(`tickers`)와 공시(`ticker`)를 섞어도 둘 다 앞쪽에 온다.

### `_plain(value)` — `frame.py:24-25`

- `isinstance(value, Enum)` 이면 `value.value`. `StrEnum` 멤버는 이미 `str` 하위형이지만, 그대로 두면 열 원소의 타입이 enum 이라 `type(x) is str` 비교·직렬화에서 차이가 난다.
- 리스트 안의 enum 은 바꾸지 않는다(그런 필드는 지금 없다).

### `to_dataframe(items)` — `frame.py:28-45`

- pandas import 실패 시 원인 예외를 `from e` 로 붙여 `ImportError("to_dataframe needs pandas: pip install 'krx-news-client[pandas]'")` (`:34-39`). `sys.modules["pandas"] = None` 인 경우도 `ImportError` 라 같은 메시지다(`tests/test_frame.py:80-83`).
- `items` 를 한 번만 순회하므로 제너레이터도 된다.
- 항목에 `model_dump` 가 없으면(`dict` 등) `AttributeError`.
- `model_dump()` 는 매 항목 전체 필드를 복사한다. 수만 건이면 메모리를 두 배로 쓴다(행 dict + DataFrame). 일반 사용량(수천 건)에서는 문제없다.
- 부작용 없음.

## 6. 오류·예외 모델

| 경로 | 언제 | 호출부가 보는 것 |
|---|---|---|
| `ImportError` (`:36-39`) | pandas 미설치 | 설치 명령이 담긴 메시지, `__cause__` 에 원래 `ImportError` |
| `AttributeError` | pydantic 모델이 아닌 항목 | 파이썬 기본 메시지 |
| pandas 내부 예외 | 거의 없다(열 이름이 문자열이고 행이 dict) | 그대로 |

## 7. 리뷰 소견

### L-1 (Low) — tz 가 섞이거나 naive 인 입력은 KST 열을 보장하지 못한다

- 위치: `src/krx_news_client/frame.py:40`, `:45`
- 문제: 모듈 docstring 은 "시각 열은 KST tz 를 그대로 가진다"고 하지만, 이는 입력이 모두 KST-aware 일 때만 참이다. 모델(`schemas.py:64`, `:81`)이 naive 를 허용하고, `TossScraper._parse_date` 는 오프셋이 붙어 오면 그 tz(예: UTC)를 그대로 둔다(`toss.py:476-478`). 이 함수는 tz 를 맞추지 않는다.
- 실패 시나리오:
  - KST 기사와 `+00:00` 기사를 함께 넣으면 pandas 가 공통 tz 를 찾지 못해 `published_at` 이 object 열(또는 pandas 버전에 따라 경고와 함께 UTC 변환)로 나온다. `.dt` 접근자가 실패하거나 정렬이 tz 별로 어긋난다.
  - 소비자가 직접 만든 naive `NewsArticle`(테스트 `tests/test_examples.py:44` 처럼)을 넣으면 tz 없는 `datetime64[ns]` 열이 되어, 그대로 `timestamptz` 에 적재하면 9시간 밀린다 — docstring 이 막겠다고 한 바로 그 사고다.
- 제안: 시각 열을 KST 로 맞춘다(naive 는 KST 로 간주 — 다른 모듈의 관례와 같다).

```python
# before
return pd.DataFrame(rows, columns=lead + [c for c in columns if c not in lead])
# after
df = pd.DataFrame(rows, columns=lead + [c for c in columns if c not in lead])
for col in ("published_at", "collected_at"):  # KST·datetime import 추가
    if col in df:
        df[col] = pd.to_datetime(
            [t.replace(tzinfo=KST) if isinstance(t, datetime) and t.tzinfo is None else t
             for t in df[col]],
            utc=True,
        ).tz_convert("Asia/Seoul")
return df
```

  (더 근본적인 처방은 모델에서 naive 를 막는 것이다 — `schemas.py.md` 7절 L-1.)
- 확신도: PLAUSIBLE (혼합 tz 일 때 pandas 의 정확한 dtype 은 버전에 따라 다르다; naive 가 그대로 남는 것은 CONFIRMED).

### Nit

- `src/krx_news_client/frame.py:42` — 빈 입력의 `published_at` 열은 object dtype 이라, 빈 프레임과 비어 있지 않은 프레임을 `pd.concat` 하면 열 dtype 이 object 로 떨어질 수 있다. 빈 경우에도 `pd.Series(dtype="datetime64[ns, Asia/Seoul]")` 로 만들면 일관된다. PLAUSIBLE.

### 확인했고 문제없는 것

- 라이브러리가 만든 결과(모두 `ZoneInfo("Asia/Seoul")`)는 `datetime64[ns, Asia/Seoul]` 열이 된다(`tests/test_frame.py::test_timestamps_stay_kst_aware`, README 테스트가 tz 이름까지 확인).
- 입력 순서 보존, 열 합집합, enum → 문자열.
- pandas 가 없어도 패키지 import 가 된다(지연 import, `TYPE_CHECKING`).
- 엑셀용 CSV 안내(`utf-8-sig`)는 docstring(`:32`)에만 있고 코드 동작에는 영향이 없다.

## 8. 테스트 커버리지

| 동작 | 테스트 |
|---|---|
| 공시 프레임 lead 열 순서, 공시 전용 열 존재, `source` 가 순수 `str` | `tests/test_frame.py::test_disclosures_frame_leads_with_readable_columns` |
| `published_at` 이 KST-aware, 오프셋 +9h | `tests/test_frame.py::test_timestamps_stay_kst_aware` |
| 뉴스·공시 혼합, 입력 순서, NaN | `tests/test_frame.py::test_news_and_filings_share_one_frame` |
| 빈 입력 → 공통 열 | `tests/test_frame.py::test_empty_input_keeps_common_columns` |
| `Company` 프레임 | `tests/test_frame.py::test_companies_frame` |
| pandas 없음 → 설치 안내 | `tests/test_frame.py::test_missing_pandas_says_how_to_install` |
| README 조각: `get_disclosures` + `to_dataframe`, tz 이름 `Asia/Seoul` | `tests/test_readme_gallery.py::test_readme_dataframe_snippet_runs` |

테스트가 없는 분기:

1. naive 또는 KST 아닌 tz 가 섞인 입력(L-1) — 지금 동작을 고정하거나 고친 동작을 확인.
2. 제너레이터 입력.
3. `collected_at` 열의 tz.
4. 열 전체 순서(지금은 앞 6개만 확인).
