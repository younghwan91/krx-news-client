# src/krx_news_client/dedup.py

기준 커밋: ed3ccab

## 2. 역할

폴링 루프용 중복 제거다(`src/krx_news_client/dedup.py:1-7`). 토스 대시보드는 스냅샷이라 30초마다 부르면 몇 분 동안 거의 같은 기사가 다시 오고, 연합뉴스 RSS 도 섹션별 최신 약 120건 스냅샷이며(`yonhap.py:15-16`), DART `scrape_disclosures` 도 어제~오늘 구간을 매번 통째로 준다. 폴링 루프는 "처음 본 것만" 넘기면 되고, 그 판단을 이 모듈이 한다. daytrade-it 의 토스·DART 폴러에 거의 같은 코드가 두 벌 있던 것을 합쳤다(`dedup.py:6`). CLAUDE.md 는 "폴링 중복 제거는 `Deduplicator`"라고 저장 책임을 호출자에게 두면서 이 클래스를 그 도구로 지정한다.

### 이 모듈을 부르는 곳

| 호출부 | 쓰는 이름 |
|---|---|
| `src/krx_news_client/__init__.py:4`, `:53` | `Deduplicator` 를 패키지 최상위로 공개 |
| `src/krx_news_client/cli.py:28` (import), `:228` (타입), `:234`, `:240`, `:257` | `watch_once` 가 연합뉴스 기사와 DART 공시를 **같은** 인스턴스로 거른다. `_cmd_watch` 가 기본 인자로 하나 만든다 |
| `tests/test_dart_extras.py:15`, `:175-201` | 단위 테스트 |
| `tests/test_cli_mcp.py:13`, `:217-222` | `watch_once` 두 바퀴 |
| `tests/test_examples.py:17`, `:48-73` | `examples/stock_alert.py` 의 `check_once` |
| `tests/test_readme_gallery.py:16`, `:75` | README 갤러리 조각 네임스페이스 |

`default_key` 는 모듈 밖에서 직접 부르는 곳이 없다(`Deduplicator` 의 기본 키 함수로만 쓰인다).

### 이 모듈이 import 하는 것

- 표준: `collections.OrderedDict`, `collections.abc.Callable`·`Hashable`·`Iterable`, `typing.Generic`·`TypeVar` (`dedup.py:11-13`)
- `krx_news_client.models.schemas` 의 `Disclosure`·`NewsArticle` (`dedup.py:15`) — `default_key` 의 분기

## 3. 공개 인터페이스

| 이름 | 종류 | 시그니처 | 반환 | 올리는 예외 | 비고 |
|---|---|---|---|---|---|
| `T` | `TypeVar` (`dedup.py:17`) | — | — | — | 항목 타입 |
| `default_key` | 함수 (`dedup.py:20-24`) | `default_key(item: NewsArticle \| Disclosure) -> Hashable` | 공시는 `"<source>:<rcept_no>"`, 그 밖은 `item.id` | `AttributeError`(`id` 없는 항목) | |
| `Deduplicator` | 제네릭 클래스 (`dedup.py:27-72`) | `Deduplicator(key: Callable[[T], Hashable] = default_key, max_size: int = 50_000)` | — | `ValueError` (`max_size < 1`) | 단일 스레드·단일 루프용 |
| `Deduplicator.__len__` | 메서드 (`dedup.py:50-51`) | `len(dedup)` | 기억 중인 키 수 | — | |
| `Deduplicator.__contains__` | 메서드 (`dedup.py:53-54`) | `item in dedup` | 본 적 있나 | 키 함수의 예외 | 기록·갱신하지 않는다 |
| `Deduplicator.filter_new` | 메서드 (`dedup.py:56-68`) | `filter_new(items: Iterable[T]) -> list[T]` | 처음 보는 항목만, 입력 순서 | 키 함수의 예외 | 본 것으로 기록 |
| `Deduplicator.mark_seen` | 메서드 (`dedup.py:70-72`) | `mark_seen(items: Iterable[T]) -> None` | `None` | 키 함수의 예외 | 재시작 직후 채워 넣기 |

기본값 `max_size=50_000` 은 생성자 인자 기본값이며 모듈 상수가 아니다(`dedup.py:42`). 키 하나는 짧은 문자열(`"yonhap:1a2b3c4d5e6f"` 등)이라 5만 개면 수 MB 수준이다.

## 4. 데이터 흐름

```mermaid
flowchart TD
    A[items] --> B["for item in items (59)"]
    B --> K["k = key(item) (60)"]
    K --> S{"k in _seen ? (61)"}
    S -- 예 --> M["_seen.move_to_end(k) (62)<br/>최근 본 것으로 갱신, 결과에서 뺌"]
    S -- 아니오 --> N["_seen[k] = None (64)<br/>fresh.append(item) (65)"]
    M --> B
    N --> B
    B -- 끝 --> E["while len(_seen) > max_size:<br/>가장 오래 안 본 키부터 popitem(last=False) (66-67)"]
    E --> R["fresh 반환 (68)"]
```

- **키**: 기본은 `default_key`. 기사(`NewsArticle`)는 `id` = `"{source}:{md5(url)[:12]}"` (`base.py:51-53`, `:178`), 공시는 `rcept_no` 가 있으면 `"dart:{rcept_no}"` (`dedup.py:22-23`), 없으면 `id`(이것도 `rcept_no` 가 든 URL 의 해시라 사실상 같은 기준). 소스 이름이 접두라 한 인스턴스로 기사와 공시를 같이 걸러도 키가 겹치지 않는다(`cli.py:234`, `:240`).
- **순서**: 결과는 입력 순서를 지킨다. 같은 배치 안의 중복도 첫 번째만 남는다(`tests/test_dart_extras.py:181-185` 의 `[1, 2, 2]` → `[1, 2]`).
- **기억 갱신(LRU)**: 이미 본 키를 다시 보면 `move_to_end` 로 "최근"으로 옮긴다(`:62`). 그래서 축출은 "가장 오래전에 **처음 본**" 것이 아니라 "가장 오래 **안 보인**" 것부터다. 스냅샷 폴링에서 아직 피드에 남아 있는 항목은 계속 갱신되어 지워지지 않는다.
- **한도**: 배치를 다 처리한 **뒤에** 크기를 `max_size` 로 줄인다(`:66-67`). 배치 처리 중에는 일시적으로 `max_size + 배치 크기` 까지 커진다.
- 시간대·HTTP 와 무관하다.

## 5. 함수·클래스별 상세

### `default_key(item)` — `dedup.py:20-24`

- `isinstance(item, Disclosure) and item.rcept_no` 이면 `f"{item.source.value}:{item.rcept_no}"` (`:22-23`). `source` 는 `NewsSource` enum 이라 `.value` 가 `"dart"`.
- 그 밖은 `item.id` (`:24`). `NewsArticle.id` 는 URL 해시라, 같은 기사의 URL 이 바뀌면(쿼리 문자열 추가 등) 다른 키가 된다 — 소스 쪽 URL 안정성에 기댄다.
- 타입 힌트 밖의 항목(예: `int`)을 기본 키로 넣으면 `AttributeError`. 그런 경우는 `key=` 를 따로 준다(테스트는 `key=lambda x: x`).

### `class Deduplicator(Generic[T])` — `dedup.py:27-72`

#### `__init__(key, max_size)` — `:39-48`

- `max_size < 1` 이면 `ValueError(f"max_size 는 1 이상이어야 합니다: {max_size}")` (`:44-45`; 0.6.0 Fixed 항목, `tests/test_dart_extras.py:176-179` 가 정확한 메시지를 확인).
- `self._key`, `self._max_size`, `self._seen = OrderedDict()` (`:46-48`). 값은 항상 `None` 이고 키만 쓴다.
- `key` 기본값에 `# type: ignore[assignment]` (`:41`) — `default_key` 는 `NewsArticle | Disclosure` 전용인데 `T` 는 임의 타입이라서다. `Deduplicator[int]()` 처럼 기본 키로 다른 타입을 쓰면 실행 시 `AttributeError`.
- `max_size` 가 실수(예: `1.5`)여도 통과한다. 축출 조건이 `len > 1.5` 라 사실상 1 이다.

#### `__len__()` — `:50-51`

- `len(self._seen)`.

#### `__contains__(item)` — `:53-54`

- `self._key(item) in self._seen`. 조회만 하고 `move_to_end` 를 하지 않으므로 축출 순서에 영향이 없다.

#### `filter_new(items)` — `:56-68`

- 4절 그림. 경계:
  - 빈 입력 → `[]`, 상태 변화 없음(축출 루프도 돌지 않는다).
  - `max_size=1` 에 `[1, 2, 3]` → 결과 `[1, 2, 3]`, 기억은 `{3}`.
  - `max_size=2` 에 `[1, 2, 3]` → 결과 `[1, 2, 3]`, 기억은 `{2, 3}`, 다음 `filter_new([1])` → `[1]` (`tests/test_dart_extras.py:187-191`).
  - 한 배치가 `max_size` 보다 크면 그 배치의 앞부분 키가 바로 지워져, 다음 폴링에 같은 항목이 "새것"으로 다시 나온다(7절 L-1).
- 키 함수가 예외를 내면 그 시점까지 처리한 항목은 이미 기록됐지만 결과 리스트는 돌려주지 못한다 — 그 항목들은 "본 것"으로 남아 다음 호출에서 걸러진다(7절 Nit).
- 부작용: `_seen` 을 바꾼다. 스레드 동기화가 없다.

#### `mark_seen(items)` — `:70-72`

- `self.filter_new(items)` 를 부르고 결과를 버린다. 이미 본 키는 `move_to_end` 로 갱신된다. 재시작 직후 DB 에 이미 있는 항목을 채워 넣는 용도(docstring `:71`).

## 6. 오류·예외 모델

| 경로 | 언제 | 호출부가 보는 것 |
|---|---|---|
| `ValueError` (`:44-45`) | `max_size < 1` | 생성 시 즉시 |
| `AttributeError` (`default_key`) | 기본 키로 `id` 없는 항목 | 그대로 |
| 사용자 키 함수의 예외 | 키 계산 실패 | 그대로, 부분 기록이 남는다 |
| `TypeError` | 키가 해시 불가(예: 리스트) | `OrderedDict` 조회에서 |

## 7. 리뷰 소견

### L-1 (Low) — 한 배치가 `max_size` 를 넘으면 같은 항목이 폴링마다 다시 "새것"이 된다

- 위치: `src/krx_news_client/dedup.py:66-67`
- 문제: 축출은 배치를 다 처리한 뒤에 "가장 오래 안 보인" 키부터다. 매 폴링 스냅샷 크기가 `max_size` 보다 크면, 이번 배치에서 가장 먼저 처리된 항목들이 곧바로 지워지고, 다음 폴링에서 같은 항목이 다시 새로 등록·반환된 뒤 또 지워진다 — 영구 재방출이다.
- 실패 시나리오: `Deduplicator(max_size=100)` 로 전체 시장 DART 공시(하루 수백~수천 건, `recent_disclosures(days=0, limit=None)`)를 폴링하면, 매 바퀴 앞쪽 `N - 100` 건이 "새 공시"로 다시 알림된다. 기본값 5만에서는 연합뉴스(약 120건)·하루치 공시로는 일어나지 않지만, `mark_seen` 으로 여러 해치 백필 키를 채우면 그 자체로 한도를 넘겨 앞쪽이 버려진다.
- 제안: 배치 크기가 한도를 넘으면 알린다(조용한 재방출 대신).

```python
# before
while len(self._seen) > self._max_size:
    self._seen.popitem(last=False)
# after
if len(fresh) > self._max_size:
    raise ValueError(
        f"batch of {len(fresh)} new items exceeds max_size={self._max_size}; "
        "raise max_size or the same items will be reported again"
    )
while len(self._seen) > self._max_size:
    self._seen.popitem(last=False)
```

  (예외가 과하다면 `logger.warning` 으로 바꾼다.)
- 확신도: CONFIRMED (축출 순서를 손으로 따라갔다: 1회차 1..120 등록 후 1..20 축출 → 2회차 1..20 재등록·반환 → 다시 1..20 축출).

### Nit

- `src/krx_news_client/dedup.py:59-65` — 키 함수가 중간 항목에서 예외를 내면 앞 항목들은 기록됐는데 결과는 반환되지 않아, 호출자는 그 항목들을 영영 받지 못한다. 키를 먼저 전부 계산한 뒤 기록하면 원자적이 된다. 기본 키(`default_key`)는 라이브러리 모델에서 실패하지 않으므로 사용자 키 함수에 한한 문제다. CONFIRMED.
- `src/krx_news_client/dedup.py:27-37` — 스레드 안전하지 않다(`OrderedDict` 변경에 잠금 없음). 폴링 루프 하나에서 쓰는 용도라 문제는 아니지만 docstring 에 적어 두면 좋다. CONFIRMED.

### 확인했고 문제없는 것

- 기사·공시 키 네임스페이스가 소스 접두로 분리돼 CLI `watch` 의 공용 인스턴스(`cli.py:234`, `:240`)에서 충돌하지 않는다.
- 공시 키가 `rcept_no` 라 DART 행의 제목 공백·정정 여부가 바뀌어도 같은 공시는 한 번만 나온다.
- 기사 키의 MD5 12자리(48비트)는 5만 개에서 충돌 확률이 무시할 만하다(생일 문제 기준 약 4×10⁻⁶).
- LRU 갱신 덕에 스냅샷에 계속 남아 있는 항목은 축출되지 않는다.
- `max_size < 1` 검사.

## 8. 테스트 커버리지

| 동작 | 테스트 |
|---|---|
| `max_size` 0·-1 거부, 정확한 메시지 | `tests/test_dart_extras.py::TestDeduplicator::test_rejects_nonpositive_max_size` |
| 배치 내·배치 간 중복, `len` | `tests/test_dart_extras.py::TestDeduplicator::test_filters_seen` |
| 한도 축출, `__contains__`, 축출 후 재등장 | `tests/test_dart_extras.py::TestDeduplicator::test_bounded_memory_evicts_oldest` |
| 공시 기본 키(`rcept_no`) | `tests/test_dart_extras.py::TestDeduplicator::test_disclosures_keyed_by_rcept_no` |
| CLI `watch_once` 두 바퀴째 빈 결과 | `tests/test_cli_mcp.py::test_watch_once_only_returns_new_items` |
| 예제 `check_once` 의 알림 한 번 | `tests/test_examples.py::test_stock_alert_check_once_alerts_matches_once`, `::test_stock_alert_check_once_ignores_unwatched` |

테스트가 없는 분기:

1. `move_to_end` 갱신(LRU) — 다시 본 오래된 키가 축출되지 않는지.
2. `mark_seen`.
3. 기사 기본 키(`NewsArticle.id`)와 `rcept_no` 없는 `Disclosure` 의 `id` 대체.
4. 배치가 `max_size` 를 넘는 경우(L-1).
