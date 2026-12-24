"""결측·중복·틀린 시각이 조용히 섞이지 않는지: 키 회전, 페이지 밀림, watch 첫 화면."""

from __future__ import annotations

import asyncio
import io
import json
import re
from datetime import datetime, timedelta

import httpx
import pytest

from krx_news_client import (
    KST,
    DartQuotaExceededError,
    DartScraper,
    NaverNewsScraper,
    TossResponseError,
    TossScraper,
    cli,
)
from krx_news_client.companies import check_ticker
from krx_news_client.queries import recent_disclosures, stock_code
from krx_news_client.scrapers.base import BaseScraper

LIST_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*")
YNA_URL = re.compile(r"https://www\.yna\.co\.kr/rss/[a-z]+\.xml")
NAVER_URL = re.compile(r"https://openapi\.naver\.com/v1/search/news\.json.*")
TOSS_URL = re.compile(r"https://wts-info-api\.tossinvest\.com/.*")
D = "20261204"


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    for cls in (BaseScraper, NaverNewsScraper, TossScraper, cli.YonhapScraper):
        monkeypatch.setattr(cls, "min_delay", 0)
        monkeypatch.setattr(cls, "max_delay", 0)
    monkeypatch.setattr(BaseScraper, "max_retries", 1)


def _row(no: str, title: str = "주요사항보고서") -> dict[str, str]:
    return {
        "corp_code": "00126380", "corp_name": "삼성전자", "stock_code": "005930", "corp_cls": "Y",
        "report_nm": title, "rcept_no": no, "rcept_dt": no[:8], "rm": "",
    }


def _page(rows, total_page=1) -> dict:
    return {"status": "000", "message": "정상", "total_page": total_page, "list": rows}


# --- DART 키 회전 -------------------------------------------------------------


async def test_overlapping_calls_each_try_every_key(httpx_mock):
    """겹친 요청이 서로의 커서를 옮겨 살아 있는 키를 건너뛰지 않는다."""

    async def answer(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0)  # 다른 요청에 차례를 넘긴다
        if request.url.params["crtfc_key"] == "DEAD":
            return httpx.Response(200, json={"status": "020", "message": "한도 초과"})
        return httpx.Response(200, json=_page([_row(f"{D}000001")]))

    httpx_mock.add_callback(answer, url=LIST_URL, is_reusable=True)
    async with DartScraper(["DEAD", "LIVE"]) as dart:
        pages = await asyncio.gather(
            *(dart.search_disclosures(bgn_de=D, end_de=D) for _ in range(5))
        )
    assert all(len(p["list"]) == 1 for p in pages)


async def test_every_key_is_tried_once_before_quota_error(httpx_mock):
    httpx_mock.add_response(
        url=LIST_URL, json={"status": "020", "message": "한도 초과"}, is_reusable=True
    )
    async with DartScraper(["a", "b", "c"]) as dart:
        with pytest.raises(DartQuotaExceededError):
            await dart.search_disclosures(bgn_de=D, end_de=D)
    assert [r.url.params["crtfc_key"] for r in httpx_mock.get_requests()] == ["a", "b", "c"]


# --- 페이지를 넘기는 사이 밀린 행 ------------------------------------------------


@pytest.fixture
def shifted_pages(httpx_mock):
    pages = {
        "1": [_row(f"{D}000009"), _row(f"{D}000008")],
        "2": [_row(f"{D}000008"), _row(f"{D}000007"), _row("", "번호 없음"), _row("", "번호 없음")],
    }
    httpx_mock.add_callback(
        lambda r: httpx.Response(200, json=_page(pages[r.url.params["page_no"]], 2)),
        url=LIST_URL, is_reusable=True,
    )


@pytest.mark.parametrize("method", ["search_disclosures_all", "search_disclosures_range"])
async def test_raw_paths_return_each_receipt_once(shifted_pages, method):
    async with DartScraper("k") as dart:
        rows = await getattr(dart, method)(bgn_de=D, end_de=D)
    # 접수번호가 없는 행은 견줄 수 없으니 버리지 않는다.
    assert [r["rcept_no"][-1:] for r in rows] == ["9", "8", "7", "", ""]


async def test_scrape_disclosures_returns_each_receipt_once(shifted_pages):
    async with DartScraper("k") as dart:
        found = await dart.scrape_disclosures(bgn_de=D, end_de=D)
    assert [d.rcept_no[-1:] for d in found] == ["9", "8", "7", "", ""]


async def test_empty_market_list_is_an_error_not_an_empty_backfill():
    async with DartScraper("k") as dart:
        with pytest.raises(ValueError, match="corp_cls"):
            await dart.search_disclosures_range(bgn_de=D, end_de=D, corp_cls=[])


async def test_keyword_matches_title_as_shown(httpx_mock):
    title = "기타경영사항(자율공시)              (임상 1상 결과)"
    httpx_mock.add_response(url=LIST_URL, json=_page([_row(f"{D}000001", title)]))
    async with DartScraper("k") as dart:
        found = await recent_disclosures(dart, keyword="기타경영사항(자율공시) (임상  1상")
    assert len(found) == 1


# --- 네이버 --------------------------------------------------------------------


async def test_naver_scrape_news_takes_one_query_string(httpx_mock):
    httpx_mock.add_response(url=NAVER_URL, json={"items": []})
    async with NaverNewsScraper("id", "secret") as naver:
        await naver.scrape_news("삼성전자")
    assert [r.url.params["query"] for r in httpx_mock.get_requests()] == ["삼성전자"]


async def test_naver_lowercase_prefix_is_stripped(httpx_mock):
    item = {
        "title": "t", "link": "https://n.example/1", "originallink": "", "description": "",
        "pubDate": "Thu, 26 Nov 2026 19:49:41 +0900",
    }
    httpx_mock.add_response(url=NAVER_URL, json={"items": [item]})
    async with NaverNewsScraper("id", "secret") as naver:
        found = await naver.search_news("삼성전자", tickers="a005930", limit=1)
    assert found[0].tickers == ["005930"]


# --- 토스 ----------------------------------------------------------------------


async def test_toss_strict_dashboard_rejects_changed_shape(httpx_mock):
    httpx_mock.add_response(url=TOSS_URL, json={"result": {"items": []}})
    async with TossScraper() as toss:
        with pytest.raises(TossResponseError, match="dashboard"):
            await toss.scrape_news(strict=True)


async def test_toss_null_fields_do_not_drop_the_feed(httpx_mock):
    base = {"title": "제목", "createdAt": "2026-12-04T09:00:00"}
    rows = [
        {**base, "newsId": "1"},
        {**base, "newsId": "2", "contentText": None, "summary": None, "source": None},
    ]
    httpx_mock.add_response(url=TOSS_URL, json={"result": {"news": rows}}, is_reusable=True)
    async with TossScraper() as toss:
        found = await toss.scrape_news()
    assert {a.news_id for a in found} == {"1", "2"}


def test_every_entry_point_reads_a_code_the_same_way():
    for raw, code in (("a005930", "005930"), ("A005930", "005930"), ("0193k0", "0193K0")):
        assert check_ticker(raw) == TossScraper._validate_code(raw) == stock_code(raw) == code
    for name in ("ABCDEF", "SIMPAC"):  # 숫자로 시작하지 않으면 회사명이다
        assert check_ticker(name) == name
        with pytest.raises(ValueError, match="KRX code"):
            TossScraper._validate_code(name)
        with pytest.raises(ValueError, match="KRX code"):
            stock_code(name)


async def test_toss_detail_without_time_is_not_stamped_now(httpx_mock):
    httpx_mock.add_response(url=TOSS_URL, json={"result": {"kr": {"title": "제목"}}})
    async with TossScraper() as toss:
        with pytest.raises(TossResponseError, match="createdAt"):
            await toss.fetch_article_detail("abc")


# --- watch: 첫 폴링이 실패한 소스 ------------------------------------------------


def _rss(*items: tuple[str, datetime]) -> bytes:
    body = "".join(
        f"<item><title>{t}</title><link>https://www.yna.co.kr/view/{t}</link>"
        f"<pubDate>{at.strftime('%a, %d %b %Y %H:%M:%S %z')}</pubDate></item>"
        for t, at in items
    )
    return f"<rss><channel>{body}</channel></rss>".encode()


def _watch(monkeypatch, rounds: int, *argv: str) -> list[dict]:
    """``rounds`` 바퀴 돌고 Ctrl+C 로 끝낸 ``watch --json`` 의 출력 줄들."""
    left = rounds

    async def tick(_seconds):
        nonlocal left
        left -= 1
        if left <= 0:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.asyncio, "sleep", tick)
    out = io.StringIO()
    assert cli.main(["watch", "--json", *argv], out=out) == 130
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_watch_hides_backlog_when_first_news_poll_fails(httpx_mock, monkeypatch):
    monkeypatch.delenv("DART_API_KEY", raising=False)
    now = datetime.now(tz=KST)
    old = ("old", now - timedelta(hours=1))
    httpx_mock.add_response(url=YNA_URL, status_code=503)
    httpx_mock.add_response(url=YNA_URL, content=_rss(old, ("new", now + timedelta(minutes=1))))
    # 기준선이 잡힌 뒤에는 발행 시각이 이른 기사도 새로 뜬 것이다.
    httpx_mock.add_response(url=YNA_URL, content=_rss(old, ("late", now - timedelta(minutes=5))))

    rows = _watch(monkeypatch, 3, "--limit", "0")

    assert [r["title"] for r in rows] == ["new", "late"]


def test_watch_tracks_each_feed_separately(httpx_mock, monkeypatch):
    monkeypatch.delenv("DART_API_KEY", raising=False)
    old = datetime.now(tz=KST) - timedelta(hours=1)
    market, economy = re.compile(r".*/market\.xml"), re.compile(r".*/economy\.xml")
    httpx_mock.add_response(url=market, content=_rss(("m1", old)), is_reusable=True)
    httpx_mock.add_response(url=economy, status_code=503)
    httpx_mock.add_response(url=economy, content=_rss(("e1", old), ("e2", old)))

    rows = _watch(monkeypatch, 2, "--limit", "0", "--feed", "market", "economy")

    assert rows == []


def test_watch_hides_filing_backlog_when_first_dart_poll_fails(httpx_mock, monkeypatch, capsys):
    monkeypatch.setenv("DART_API_KEY", "k")
    monkeypatch.setattr(cli, "MIN_DART_INTERVAL", 0)
    httpx_mock.add_response(url=YNA_URL, content=_rss(), is_reusable=True)
    httpx_mock.add_response(url=LIST_URL, json={"status": "800", "message": "점검"})
    httpx_mock.add_response(url=LIST_URL, json=_page([_row(f"{D}000001")]))
    httpx_mock.add_response(url=LIST_URL, json=_page([_row(f"{D}000002"), _row(f"{D}000001")]))

    rows = _watch(monkeypatch, 3, "--limit", "0", "--dart-interval", "0")

    assert [r["rcept_no"] for r in rows] == [f"{D}000002"]
    assert "800" in capsys.readouterr().err  # 목록 조회 오류도 한 줄 알린다
