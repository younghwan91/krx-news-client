"""``krx-news watch`` 가 DART 쪽 오류 한 번에 멈추지 않는지(#52)."""

from __future__ import annotations

import io
import re
from pathlib import Path

import pytest

from krx_news_client import DartScraper, Deduplicator, YonhapScraper
from krx_news_client.cli import main, watch_once
from krx_news_client.scrapers.base import BaseScraper
from krx_news_client.scrapers.dart import DartQuotaExceededError
from tests.conftest import CORP_CODE_URL

FIXTURES = Path(__file__).resolve().parent / "fixtures"
LIST_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*")
YNA_URL = re.compile(r"https://www\.yna\.co\.kr/rss/[a-z]+\.xml")
SECRET = "watch-secret-key"


@pytest.fixture
def news_only(httpx_mock, monkeypatch):
    """연합뉴스는 정상, DART 는 테스트마다 따로 목을 단다."""
    for cls in (BaseScraper, YonhapScraper):
        monkeypatch.setattr(cls, "min_delay", 0)
        monkeypatch.setattr(cls, "max_delay", 0)
    monkeypatch.setattr(BaseScraper, "max_retries", 1)  # 503 재시도 대기 없이
    monkeypatch.setenv("DART_API_KEY", SECRET)
    monkeypatch.setenv("NO_COLOR", "1")
    httpx_mock.add_response(
        url=YNA_URL, content=(FIXTURES / "yonhap_market.xml").read_bytes(),
        is_reusable=True, is_optional=True,
    )
    return httpx_mock


def test_watch_once_keeps_news_when_company_list_fails(news_only, capsys):
    news_only.add_response(url=CORP_CODE_URL, status_code=503, is_reusable=True)
    out = io.StringIO()

    code = main(["watch", "--once", "--ticker", "005930", "101000"], out=out)

    assert code == 0
    assert "KS인더스트리" in out.getvalue()  # 키 없이도 되는 뉴스는 계속 나온다
    err = capsys.readouterr().err
    assert "DART 오류로 이번 공시 폴링을 건너뜁니다" in err
    assert SECRET not in err and SECRET not in out.getvalue()


def test_watch_once_json_keeps_stdout_pure_on_dart_error(news_only, capsys):
    news_only.add_response(url=CORP_CODE_URL, status_code=503, is_reusable=True)
    out = io.StringIO()

    assert main(["watch", "--once", "--json", "--ticker", "101000"], out=out) == 0

    assert all(line.startswith("{") for line in out.getvalue().splitlines())
    assert "DART" in capsys.readouterr().err


def test_watch_once_quota_pauses_disclosures(news_only, capsys):
    news_only.add_response(
        url=LIST_URL, json={"status": "020", "message": "요청 제한을 초과하였습니다."},
        is_reusable=True,
    )

    assert main(["watch", "--once"], out=io.StringIO()) == 0

    assert "오늘은 공시 폴링을 멈추고 뉴스만 계속합니다" in capsys.readouterr().err


async def test_watch_once_collects_dart_errors_and_returns_news(news_only):
    news_only.add_response(
        url=LIST_URL, json={"status": "020", "message": "요청 제한을 초과하였습니다."},
        is_reusable=True,
    )
    errors: list[Exception] = []
    async with YonhapScraper() as yna, DartScraper("k") as dart:
        found = await watch_once(
            yna, dart, Deduplicator(), set(), ["market"], dart_errors=errors
        )
    assert found  # 기사는 이미 본 것으로 표시됐으니 이번 바퀴에 돌려줘야 한다
    assert len(errors) == 1 and isinstance(errors[0], DartQuotaExceededError)


async def test_watch_once_still_raises_without_error_list(news_only):
    news_only.add_response(url=CORP_CODE_URL, status_code=503, is_reusable=True)
    async with YonhapScraper() as yna, DartScraper("k") as dart:
        with pytest.raises(Exception, match="503"):
            await watch_once(yna, dart, Deduplicator(), {"005930"}, ["market"])
