"""한 번 부르고 끝나는 조회는 외부 오류를 "결과 없음"으로 돌려주지 않는다.

AUDIT_MASTER.md H1·H2·C1 의 회귀 테스트다.

- ``get_disclosures``·CLI ``dart``·MCP ``recent_disclosures``: DART 키 오류·점검을 예전에는
  빈 목록으로 돌려줬다. 사용자는 "공시가 없다"고 믿고, MCP 에서는 모델이 그렇게 답했다.
- CLI ``news``: 연합뉴스 장애를 "기사 없음"(종료 0)으로 보여 줬다.
- 폴링(``krx-news watch``)만 관용으로 남는다: 한 바퀴의 실패로 루프가 죽으면 안 된다.
"""

from __future__ import annotations

import io
import json
import re
import tomllib
from pathlib import Path

import httpx
import pytest

from krx_news_client import (
    DartAPIError,
    DartScraper,
    Deduplicator,
    Disclosure,
    YonhapScraper,
    get_disclosures,
)
from krx_news_client.cli import main, watch_once
from krx_news_client.queries import recent_disclosures
from krx_news_client.scrapers.base import BaseScraper
from tests.conftest import CORP_CODE_URL, FIXTURES, corp_code_zip

ROOT = Path(__file__).resolve().parent.parent
LIST_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*")
YNA_URL = re.compile(r"https://www\.yna\.co\.kr/rss/[a-z]+\.xml")
BAD_KEY = {"status": "010", "message": "등록되지 않은 키입니다."}


@pytest.fixture
def fast(monkeypatch):
    for cls in (BaseScraper, YonhapScraper):
        monkeypatch.setattr(cls, "min_delay", 0)
        monkeypatch.setattr(cls, "max_delay", 0)
    monkeypatch.setattr(BaseScraper, "max_retries", 1)  # 재시도 대기 없이 바로 실패
    monkeypatch.setenv("DART_API_KEY", "test-key")
    monkeypatch.setenv("NO_COLOR", "1")


async def _mcp_message(arguments: dict) -> str:
    from krx_news_client.mcp_server import build_server

    server = build_server(lambda: DartScraper("k"))
    try:
        result = await server.call_tool("recent_disclosures", arguments)
    except Exception as e:  # noqa: BLE001 -- SDK 버전에 따라 오류 결과 또는 예외
        return str(e)
    assert result.is_error, result
    return json.dumps(result.model_dump(mode="json"), ensure_ascii=False)


# --- queries / get_disclosures -----------------------------------------------


async def test_whole_market_query_raises_on_dart_error(httpx_mock, fast):
    httpx_mock.add_response(url=LIST_URL, json=BAD_KEY)
    async with DartScraper("k") as dart:
        with pytest.raises(DartAPIError, match="010"):
            await recent_disclosures(dart)


async def test_per_company_query_raises_instead_of_dropping_the_company(httpx_mock, fast):
    httpx_mock.add_response(url=CORP_CODE_URL, content=corp_code_zip())
    httpx_mock.add_response(url=LIST_URL, json=BAD_KEY)
    async with DartScraper("k") as dart:
        with pytest.raises(DartAPIError, match="010"):
            await recent_disclosures(dart, tickers=["삼성전자"], days=30)


async def test_http_failure_after_retries_propagates(httpx_mock, fast):
    httpx_mock.add_response(url=LIST_URL, status_code=503)
    async with DartScraper("k") as dart:
        with pytest.raises(httpx.HTTPStatusError):
            await recent_disclosures(dart)


def test_get_disclosures_raises_on_dart_error(httpx_mock, fast):
    httpx_mock.add_response(url=LIST_URL, json=BAD_KEY)
    with pytest.raises(DartAPIError, match="010"):
        get_disclosures()


async def test_lenient_scrape_disclosures_is_still_the_default(httpx_mock, fast):
    # 폴링용 공개 메서드의 기본 동작은 그대로다(소비자 폴러가 기대한다).
    httpx_mock.add_response(url=LIST_URL, json=BAD_KEY)
    async with DartScraper("k") as dart:
        assert await dart.scrape_disclosures() == []


async def test_watch_poll_keeps_news_on_a_dart_error(httpx_mock, fast):
    httpx_mock.add_response(url=YNA_URL, content=(FIXTURES / "yonhap_market.xml").read_bytes())
    httpx_mock.add_response(url=LIST_URL, json=BAD_KEY)
    async with YonhapScraper() as yna, DartScraper("k") as dart:
        errors: list[Exception] = []
        found = await watch_once(
            yna, dart, Deduplicator(), set(), ["market"], dart_errors=errors, failed_feeds=[]
        )
    assert len(errors) == 1
    assert found and not any(isinstance(x, Disclosure) for x in found)


# --- CLI ---------------------------------------------------------------------


def test_cli_dart_reports_dart_error(httpx_mock, fast, capsys):
    httpx_mock.add_response(url=LIST_URL, json=BAD_KEY)
    out = io.StringIO()
    assert main(["dart"], out=out) == 1
    assert "010" in capsys.readouterr().err
    assert "조건에 맞는 공시가 없습니다" not in out.getvalue()


def test_cli_news_reports_feed_outage(httpx_mock, fast, capsys):
    httpx_mock.add_response(url=YNA_URL, status_code=503)
    out = io.StringIO()
    assert main(["news"], out=out) == 1
    assert "503" in capsys.readouterr().err
    assert "기사가 지금 피드에 없습니다" not in out.getvalue()


def test_cli_news_broken_feed_is_a_source_error_not_a_bad_argument(httpx_mock, fast, capsys):
    # YonhapFeedError 는 ValueError 하위다. "잘못된 인자"(2)가 아니라 외부 오류(1)로 끝난다.
    httpx_mock.add_response(url=YNA_URL, content=b"<html><body>maintenance</body></html>")
    assert main(["news"], out=io.StringIO()) == 1
    assert "Yonhap" in capsys.readouterr().err


def test_cli_bad_argument_still_exits_2(capsys):
    assert main(["news", "--ticker", "12"], out=io.StringIO()) == 2
    assert "6-character" in capsys.readouterr().err


# --- MCP ---------------------------------------------------------------------


async def test_mcp_reports_dart_error_instead_of_empty_list(httpx_mock, fast):
    pytest.importorskip("mcp")
    httpx_mock.add_response(url=LIST_URL, json=BAD_KEY)
    assert "010" in await _mcp_message({})


async def test_mcp_reports_http_failure(httpx_mock, fast):
    pytest.importorskip("mcp")
    httpx_mock.add_response(url=LIST_URL, status_code=503)
    message = await _mcp_message({})
    assert "503" in message and "test-key" not in message and "crtfc_key=k&" not in message


# --- packaging ---------------------------------------------------------------


def test_windows_install_pulls_tzdata():
    # schemas.py 가 import 때 ZoneInfo("Asia/Seoul") 를 만든다. Windows 에는 시간대 DB 가 없다.
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    deps = [d.replace(" ", "") for d in project["dependencies"]]
    assert any(d.startswith("tzdata;") and "win32" in d for d in deps), deps
