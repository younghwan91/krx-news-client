"""환경변수 이름·기본값·호출 한도를 한 곳에 모은 타입 있는 설정.

라이브러리가 읽는 환경변수와, 코드 여기저기 숫자로 박혀 있던 기본값을 여기 둔다.
각 모듈의 옛 상수(``queries.MAX_DAYS``·``companies.CACHE_SECONDS``·
``scrapers.dart.DEFAULT_KEY_ENV`` 등)는 이 값을 가리키는 별칭으로 남아 있다 -- 기존
import 는 그대로 동작한다.

- **환경변수는 부를 때마다 읽는다.** ``Settings.from_env()`` 는 캐시하지 않는다. 테스트의
  ``monkeypatch.setenv``·노트북에서 나중에 넣은 키가 그대로 보이게 하기 위해서다.
- **키 값은 repr 에 싣지 않는다.** ``Settings`` 를 로그에 찍어도 "설정됨/개수"만 나온다.
- 외부 API 의 프로토콜 한도(DART 3개월 검색 기간, 네이버 ``display``·``start``, 토스 페이지
  크기·오프셋)는 실측 날짜와 근거가 붙어 있는 각 스크레이퍼 모듈에 그대로 둔다.

pydantic-settings 를 쓰지 않는다 -- 의존성을 늘리지 않으려고 표준 라이브러리 dataclass 만 쓴다.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

# --- 환경변수 이름 -------------------------------------------------------------

#: DART 키. ``DartScraper.from_env`` 가 이 순서대로 읽어 로테이션한다
#: (scalp-it ``adapters/dart.py`` 와 같은 이름).
DART_API_KEY_ENV = "DART_API_KEY"
DART_KEY_ENV: tuple[str, ...] = (DART_API_KEY_ENV, "DART_API_KEY_2", "DART_API_KEY_3")
#: 네이버 검색 API Client ID·Secret.
NAVER_CLIENT_ID_ENV = "NAVER_CLIENT_ID"
NAVER_CLIENT_SECRET_ENV = "NAVER_CLIENT_SECRET"
NAVER_KEY_ENV: tuple[str, ...] = (NAVER_CLIENT_ID_ENV, NAVER_CLIENT_SECRET_ENV)
#: 값이 있으면(빈 문자열이 아니면) CLI 가 색을 끈다(https://no-color.org).
NO_COLOR_ENV = "NO_COLOR"


def read_env_values(
    names: Sequence[str], env: Mapping[str, str] | None = None
) -> tuple[str, ...]:
    """``names`` 순서대로 값을 읽어 앞뒤 공백을 걷고, 빈 값은 뺀다.

    ``env`` 가 None 이면 ``os.environ``. 값은 돌려줄 뿐 찍지 않는다.
    """
    source = os.environ if env is None else env
    values = (str(source.get(name) or "").strip() for name in names)
    return tuple(v for v in values if v)


@dataclass(frozen=True)
class Settings:
    """환경변수에서 읽은 실행 설정. ``Settings.from_env()`` 로 만든다.

    키 필드는 ``repr=False`` 라 ``repr(settings)`` 에 값이 나오지 않는다.
    """

    #: 설정된 DART 키(``DART_API_KEY``·``_2``·``_3`` 순서, 빈 값 제외).
    dart_api_keys: tuple[str, ...] = field(default=(), repr=False)
    naver_client_id: str = field(default="", repr=False)
    naver_client_secret: str = field(default="", repr=False)
    #: ``NO_COLOR`` 가 비어 있지 않은 값인가.
    no_color: bool = False

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        source = os.environ if env is None else env
        return cls(
            dart_api_keys=read_env_values(DART_KEY_ENV, source),
            naver_client_id=str(source.get(NAVER_CLIENT_ID_ENV) or "").strip(),
            naver_client_secret=str(source.get(NAVER_CLIENT_SECRET_ENV) or "").strip(),
            no_color=bool(source.get(NO_COLOR_ENV)),
        )

    @property
    def has_dart_key(self) -> bool:
        return bool(self.dart_api_keys)

    @property
    def has_naver_keys(self) -> bool:
        return bool(self.naver_client_id and self.naver_client_secret)

    def __repr__(self) -> str:  # 키 값 대신 개수·설정 여부만
        return (
            f"{type(self).__name__}(dart_api_keys=<{len(self.dart_api_keys)} set>, "
            f"naver_keys={'set' if self.has_naver_keys else 'unset'}, "
            f"no_color={self.no_color})"
        )


# --- HTTP 기본값 ---------------------------------------------------------------


@dataclass(frozen=True)
class HttpPolicy:
    """``BaseScraper`` 의 요청 기본값. 소스별 지연(``min_delay``·``max_delay``)은 각
    스크레이퍼 클래스가 이유와 함께 덮어쓴다."""

    timeout: float = 15.0
    max_retries: int = 3
    min_delay: float = 0.5
    max_delay: float = 2.0
    #: 429 의 대기: ``min(rate_limit_backoff_cap, 2**attempt * rate_limit_backoff_base)`` 초.
    rate_limit_backoff_base: int = 5
    rate_limit_backoff_cap: int = 60

    def retry_wait(self, attempt: int, status_code: int | None = None) -> int:
        """``attempt`` 번째 실패 뒤 기다릴 초.

        429 는 길게, 그 밖(5xx·연결 오류)은 ``2**attempt``.
        """
        if status_code == 429:
            return min(self.rate_limit_backoff_cap, 2**attempt * self.rate_limit_backoff_base)
        return 2**attempt


HTTP = HttpPolicy()


# --- 조회 한도(CLI·MCP·easy 공통) --------------------------------------------


@dataclass(frozen=True)
class QueryLimits:
    """``queries.recent_disclosures``·``disclosure_text`` 의 한도와 기본값."""

    #: 전체 시장 검색(``corp_code`` 없음)의 최대 일수. 하루에도 수십 페이지라 키 한도를 지킨다.
    max_days: int = 7
    #: 종목을 이만큼까지 주면 회사별(``corp_code``)로 검색한다.
    max_tickers_per_company_search: int = 10
    #: 회사별 검색의 최대 기간(약 10년).
    max_company_days: int = 3660
    #: 공시 원문 텍스트를 자르는 기본 글자 수.
    default_max_chars: int = 8000


QUERY_LIMITS = QueryLimits()


@dataclass(frozen=True)
class WatchLimits:
    """``krx-news watch`` 의 폴링 간격(초): 기본값과 최소값."""

    #: ``--interval`` 기본값.
    default_interval: int = 60
    #: ``--dart-interval`` 기본값. 5분 간격이면 하루 한도의 3분의 1 안쪽.
    default_dart_interval: int = 300

    #: 연합뉴스 RSS 를 이보다 자주 부르지 않는다 -- 공개 피드에 예의를 지킨다.
    min_interval: int = 30
    #: DART 전체 시장 검색은 한 번에 수십 호출이다.
    min_dart_interval: int = 120


WATCH_LIMITS = WatchLimits()


@dataclass(frozen=True)
class CacheSettings:
    """메모리 캐시 크기·수명."""

    #: DART 회사 목록을 다시 받기 전까지 쓰는 시간(초). 상장·사명 변경은 하루 단위면 충분하다.
    company_cache_seconds: int = 24 * 60 * 60
    #: ``Deduplicator`` 가 기억하는 키 수 기본값.
    dedup_max_size: int = 50_000


CACHE = CacheSettings()


__all__ = [
    "CACHE",
    "DART_API_KEY_ENV",
    "DART_KEY_ENV",
    "HTTP",
    "NAVER_CLIENT_ID_ENV",
    "NAVER_CLIENT_SECRET_ENV",
    "NAVER_KEY_ENV",
    "NO_COLOR_ENV",
    "QUERY_LIMITS",
    "WATCH_LIMITS",
    "CacheSettings",
    "HttpPolicy",
    "QueryLimits",
    "Settings",
    "WatchLimits",
    "read_env_values",
]
