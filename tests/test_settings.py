"""``settings`` 모듈과 모듈 경계 TypedDict.

값은 리팩터링 전(0.6.1) 코드에 박혀 있던 숫자·이름 그대로다. 여기서 바뀌면 소비자
(scalp-it·daytrade-it·quant-airflow)가 보는 기본값이 바뀐 것이다.
"""

from __future__ import annotations

from datetime import datetime

from krx_news_client import cli, companies, queries
from krx_news_client.dedup import Deduplicator
from krx_news_client.models.payloads import DISCLOSURE_ROW_FIELDS, DisclosureRow
from krx_news_client.models.schemas import KST, Disclosure, NewsSource
from krx_news_client.scrapers import dart, naver
from krx_news_client.scrapers.base import BaseScraper
from krx_news_client.settings import (
    CACHE,
    DART_KEY_ENV,
    HTTP,
    QUERY_LIMITS,
    WATCH_LIMITS,
    Settings,
    read_env_values,
)

# --- 환경변수 ------------------------------------------------------------------


def test_env_names_are_unchanged():
    assert DART_KEY_ENV == ("DART_API_KEY", "DART_API_KEY_2", "DART_API_KEY_3")
    assert dart.DEFAULT_KEY_ENV == DART_KEY_ENV
    assert (naver.CLIENT_ID_ENV, naver.CLIENT_SECRET_ENV) == (
        "NAVER_CLIENT_ID",
        "NAVER_CLIENT_SECRET",
    )


def test_read_env_values_strips_and_skips_empty():
    env = {"A": " x ", "B": "", "C": "   ", "D": "y"}
    assert read_env_values(["A", "B", "C", "D", "MISSING"], env) == ("x", "y")


def test_settings_from_env_mapping():
    env = {
        "DART_API_KEY": "k1",
        "DART_API_KEY_3": " k3 ",
        "NAVER_CLIENT_ID": "id",
        "NAVER_CLIENT_SECRET": "",
        "NO_COLOR": "1",
    }
    settings = Settings.from_env(env)
    assert settings.dart_api_keys == ("k1", "k3")
    assert settings.has_dart_key
    assert not settings.has_naver_keys  # 시크릿이 비었다
    assert settings.no_color


def test_settings_empty_env():
    settings = Settings.from_env({})
    assert settings == Settings()
    assert not settings.has_dart_key and not settings.has_naver_keys and not settings.no_color


def test_settings_reads_os_environ_each_call(monkeypatch):
    monkeypatch.setenv("NAVER_CLIENT_ID", "id")
    monkeypatch.setenv("NAVER_CLIENT_SECRET", "secret")
    assert Settings.from_env().has_naver_keys
    monkeypatch.delenv("NAVER_CLIENT_SECRET")
    assert not Settings.from_env().has_naver_keys


def test_settings_repr_hides_secret_values():
    settings = Settings.from_env(
        {"DART_API_KEY": "dart-secret", "NAVER_CLIENT_ID": "nid", "NAVER_CLIENT_SECRET": "nsec"}
    )
    text = repr(settings)
    assert "dart-secret" not in text and "nid" not in text and "nsec" not in text
    assert "<1 set>" in text and "naver_keys=set" in text


def test_dart_from_env_still_rotates_in_order():
    scraper = dart.DartScraper.from_env(env={"DART_API_KEY_2": "b", "DART_API_KEY": "a"})
    assert scraper.api_keys == ["a", "b"]


# --- 숫자 기본값 ----------------------------------------------------------------


def test_http_defaults_are_unchanged():
    assert (BaseScraper.timeout, BaseScraper.max_retries) == (15.0, 3)
    assert (BaseScraper.min_delay, BaseScraper.max_delay) == (0.5, 2.0)
    assert (HTTP.timeout, HTTP.max_retries, HTTP.min_delay, HTTP.max_delay) == (15.0, 3, 0.5, 2.0)


def test_retry_wait_matches_old_formula():
    for attempt in range(1, 6):
        assert HTTP.retry_wait(attempt, 429) == min(60, 2**attempt * 5)
        assert HTTP.retry_wait(attempt, 503) == 2**attempt
        assert HTTP.retry_wait(attempt) == 2**attempt


def test_query_limits_and_legacy_aliases():
    assert (queries.MAX_DAYS, queries.MAX_TICKERS_PER_COMPANY_SEARCH, queries.MAX_COMPANY_DAYS) == (
        7,
        10,
        3660,
    )
    assert queries.MAX_DAYS == QUERY_LIMITS.max_days
    assert QUERY_LIMITS.default_max_chars == 8000


def test_cache_and_watch_defaults():
    assert companies.CACHE_SECONDS == CACHE.company_cache_seconds == 86_400
    assert CACHE.dedup_max_size == 50_000
    assert Deduplicator()._max_size == 50_000
    assert (cli.MIN_WATCH_INTERVAL, cli.MIN_DART_INTERVAL) == (30, 120)
    assert (WATCH_LIMITS.default_interval, WATCH_LIMITS.default_dart_interval) == (60, 300)


def test_cli_parser_defaults_are_unchanged():
    parser = cli.build_parser()
    watch = parser.parse_args(["watch"])
    assert (watch.interval, watch.dart_interval) == (60, 300)
    doc = parser.parse_args(["doc", "20261204000001"])
    assert doc.max_chars == 8000


# --- 출력 행 --------------------------------------------------------------------


def _filing() -> Disclosure:
    return Disclosure(
        id="dart:1", source=NewsSource.DART, title="주요사항보고서", url="https://dart.example/1",
        company="A", ticker="000001", published_at=datetime(2026, 12, 4, tzinfo=KST),
        rcept_no="20261204000001", corp_cls="Y",
    )


def test_disclosure_row_fields_match_old_csv_columns():
    assert cli.DISCLOSURE_FIELDS == (
        "rcept_no", "date", "company", "ticker", "title", "market", "is_correction", "url",
    )
    assert DISCLOSURE_ROW_FIELDS == tuple(DisclosureRow.__annotations__)


def test_typed_and_legacy_rows_are_equal():
    typed = queries.to_disclosure_row(_filing())
    legacy = queries.disclosure_row(_filing())
    assert typed == legacy
    assert tuple(legacy) == DISCLOSURE_ROW_FIELDS
    assert type(legacy) is dict
