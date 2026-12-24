"""실패가 "결과 없음"·빈 메시지·트레이스백으로 보이지 않는지."""

from __future__ import annotations

import io
import re
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from krx_news_client import (
    DartAPIError,
    DartScraper,
    NaverAPIError,
    YonhapFeedError,
    cli,
    get_news,
    search_news,
)
from krx_news_client.doctor import run_doctor
from krx_news_client.scrapers.base import BaseScraper
from tests.conftest import CORP_CODE_URL, corp_code_zip

FIXTURES = Path(__file__).resolve().parent / "fixtures"
RSS = (FIXTURES / "yonhap_market.xml").read_bytes()
LIST_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*")
YNA_URL = re.compile(r"https://www\.yna\.co\.kr/rss/[a-z]+\.xml")
NAVER_URL = re.compile(r"https://openapi\.naver\.com/v1/search/news\.json.*")
UNREADABLE_RSS = re.sub(rb"<pubDate>.*?</pubDate>", b"<pubDate>2026/12/24</pubDate>", RSS)


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    for cls in (BaseScraper, cli.YonhapScraper, cli.NaverNewsScraper):
        monkeypatch.setattr(cls, "min_delay", 0)
        monkeypatch.setattr(cls, "max_delay", 0)
    monkeypatch.setattr(BaseScraper, "max_retries", 1)
    for name in ("DART_API_KEY", "DART_API_KEY_2", "DART_API_KEY_3"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("NAVER_CLIENT_ID", "id")
    monkeypatch.setenv("NAVER_CLIENT_SECRET", "secret")


# --- 형식이 바뀐 응답 ------------------------------------------------------------


def test_unreadable_feed_is_an_error(httpx_mock, capsys):
    httpx_mock.add_response(url=YNA_URL, content=UNREADABLE_RSS, is_reusable=True)
    with pytest.raises(YonhapFeedError, match="none of the"):
        get_news()
    assert cli.main(["news"], out=io.StringIO()) == 1
    assert "none of the" in capsys.readouterr().err


def test_feed_without_items_is_still_empty(httpx_mock):
    httpx_mock.add_response(url=YNA_URL, content=b"<rss><channel></channel></rss>")
    assert get_news() == []


@pytest.mark.parametrize(
    "body",
    [
        {"json": {"items": [{"title": "t", "link": "https://n/1", "pubDate": "2026/12/24"}]}},
        {"text": "<html>점검 중</html>"},
    ],
)
def test_unreadable_naver_answer_is_an_api_error(httpx_mock, body):
    httpx_mock.add_response(url=NAVER_URL, **body)
    with pytest.raises(NaverAPIError):
        search_news("삼성전자")


async def test_company_list_without_companies_is_not_cached(httpx_mock):
    httpx_mock.add_response(url=CORP_CODE_URL, content=corp_code_zip([]))
    async with DartScraper("k") as dart:
        with pytest.raises(DartAPIError, match="no listed companies"):
            await dart.fetch_companies()


# --- 메시지·인자 -----------------------------------------------------------------


def test_timeout_message_is_not_empty(httpx_mock, capsys):
    httpx_mock.add_exception(httpx.ReadTimeout(""), url=YNA_URL)
    assert cli.main(["news"], out=io.StringIO()) == 1
    assert "ReadTimeout (timeout 15s)" in capsys.readouterr().err


@pytest.mark.parametrize("limit", [0, -1])
def test_news_limit_below_one_is_rejected(limit, capsys):
    with pytest.raises(ValueError, match="limit"):
        get_news(limit=limit)
    assert cli.main(["news", "-n", str(limit)], out=io.StringIO()) == 2
    assert "--limit" in capsys.readouterr().err


def test_empty_feed_list_is_rejected():
    with pytest.raises(ValueError, match="feeds is empty"):
        get_news([])


# --- 키 -------------------------------------------------------------------------


def test_spare_dart_key_alone_enables_names_and_filings(httpx_mock, monkeypatch):
    monkeypatch.setenv("DART_API_KEY_2", "spare")
    httpx_mock.add_response(url=CORP_CODE_URL, content=corp_code_zip())
    httpx_mock.add_response(url=YNA_URL, content=RSS, is_reusable=True)
    httpx_mock.add_response(url=LIST_URL, json={"status": "013", "message": "없음"})
    out = io.StringIO()
    assert cli.main(["news", "-t", "삼성전자"], out=io.StringIO()) == 0
    assert cli.main(["watch", "--once"], out=out) == 0
    assert "DART 공시" in out.getvalue()


def test_blank_dart_key_counts_as_unset(httpx_mock, monkeypatch):
    monkeypatch.setenv("DART_API_KEY", " ")
    httpx_mock.add_response(url=YNA_URL, content=RSS, is_reusable=True)
    assert cli.main(["news", "-t", "005930"], out=io.StringIO()) == 0
    assert cli.main(["watch", "--once"], out=io.StringIO()) == 0


async def test_doctor_names_the_missing_half_of_the_naver_pair(httpx_mock):
    httpx_mock.add_response(url=YNA_URL, content=RSS)
    out = io.StringIO()
    assert await run_doctor(out, env={"NAVER_CLIENT_ID": "id-value"}) == 1
    assert "NAVER_CLIENT_SECRET 가 비어" in out.getvalue()
    assert "id-value" not in out.getvalue()


# --- watch --once 종료 코드 ---------------------------------------------------------


@pytest.mark.parametrize(
    ("news", "dart", "code"), [(503, "010", 1), (200, "010", 0), (503, "013", 0)]
)
def test_watch_once_fails_only_when_every_source_failed(
    httpx_mock, monkeypatch, capsys, news, dart, code
):
    monkeypatch.setenv("DART_API_KEY", "k")
    httpx_mock.add_response(url=YNA_URL, status_code=news, content=RSS)
    httpx_mock.add_response(url=LIST_URL, json={"status": dart, "message": "m"})
    assert cli.main(["watch", "--once"], out=io.StringIO()) == code


# --- 출력 실패 ---------------------------------------------------------------------


def test_unwritable_csv_path_is_one_line(httpx_mock, tmp_path, capsys):
    httpx_mock.add_response(url=YNA_URL, content=RSS)
    path = tmp_path / "none" / "x.csv"
    assert cli.main(["news", "--csv", str(path)], out=io.StringIO()) == 1
    err = capsys.readouterr().err
    assert err.startswith("krx-news: ") and len(err.splitlines()) == 1


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX 파이프")
def test_closed_pipe_ends_quietly():
    # 진짜 stdout 버퍼·종료 처리를 보려고 별도 프로세스로 돌린다. 네트워크는 쓰지 않는다.
    script = (
        "import sys\n"
        "from krx_news_client import cli\n"
        "async def flood(args, out):\n"
        "    for _ in range(20000): print('x' * 50, file=out)\n"
        "    return 0\n"
        "cli._COMMANDS['doctor'] = flood\n"
        "sys.exit(cli.main(['doctor']))\n"
    )
    with subprocess.Popen(
        [sys.executable, "-c", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as process:
        assert process.stdout is not None and process.stderr is not None
        process.stdout.readline()
        process.stdout.close()
        err = process.stderr.read()
        assert process.wait(timeout=60) == 0
    assert err == b""
