"""HTTP 를 타는 경계 사례(재시도·타임아웃, DART 상태, 네이버 인자·오류, 연합뉴스 피드).

모든 요청은 pytest-httpx 로 막는다. 재시도 대기는 ``scrapers.base`` 가 보는 ``asyncio`` 만
바꿔 기록만 하고 기다리지 않는다(전역 ``asyncio.sleep`` 은 건드리지 않는다).
"""

from __future__ import annotations

import asyncio
import io
import re
import zipfile
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest

from krx_news_client.models.schemas import KST, NewsCategory, NewsSource
from krx_news_client.scrapers import base as base_module
from krx_news_client.scrapers.base import BaseScraper
from krx_news_client.scrapers.dart import (
    DETAIL_URL,
    DartAPIError,
    DartQuotaExceededError,
    DartScraper,
    quarter_ranges,
)
from krx_news_client.scrapers.naver import (
    NaverAPIError,
    NaverNewsScraper,
    clean_text,
    parse_pub_date,
)
from krx_news_client.scrapers.yonhap import (
    YonhapFeedError,
    YonhapScraper,
    extract_tickers,
    parse_rss_date,
)

SECRET = "EDGEIOKEY0123456789abcdef"
KST_OFFSET = timedelta(hours=9)
URL = "https://example.com/data"
NAVER_URL = re.compile(r"https://openapi\.naver\.com/v1/search/news\.json.*")
YNA_MARKET = "https://www.yna.co.kr/rss/market.xml"
YNA_ECONOMY = "https://www.yna.co.kr/rss/economy.xml"


@pytest.fixture(autouse=True)
def sleeps(monkeypatch) -> list[float]:
    """지연을 0 으로, 재시도 대기는 기록만. 테스트는 이 목록으로 대기 시간을 확인한다."""
    for cls in (BaseScraper, YonhapScraper, NaverNewsScraper):
        monkeypatch.setattr(cls, "min_delay", 0)
        monkeypatch.setattr(cls, "max_delay", 0)
    waits: list[float] = []

    async def fake_sleep(delay, *args, **kwargs):
        waits.append(delay)

    # base.py 는 asyncio.sleep·asyncio.get_running_loop 만 쓴다(base.py:92,106,115,145,154).
    fake_asyncio = SimpleNamespace(sleep=fake_sleep, get_running_loop=asyncio.get_running_loop)
    monkeypatch.setattr(base_module, "asyncio", fake_asyncio)
    return waits


class PlainScraper(BaseScraper):
    source = NewsSource.YONHAP
    base_url = "https://example.com"

    async def scrape_news(self):
        return []


# --- BaseScraper 재시도 ----------------------------------------------------------


class TestRetry:
    async def test_5xx_exhausts_retries_with_exponential_backoff(self, httpx_mock, sleeps):
        httpx_mock.add_response(url=URL, status_code=503, is_reusable=True)
        async with PlainScraper() as scraper:
            with pytest.raises(httpx.HTTPStatusError) as info:
                await scraper.fetch(URL)
        assert info.value.response.status_code == 503
        assert len(httpx_mock.get_requests(url=URL)) == PlainScraper.max_retries == 3
        assert sleeps == [2, 4]  # base.py:140 -- 2**attempt, 마지막 시도 뒤엔 기다리지 않는다

    async def test_5xx_then_success(self, httpx_mock, sleeps):
        httpx_mock.add_response(url=URL, status_code=502)
        httpx_mock.add_response(url=URL, json={"ok": True})
        async with PlainScraper() as scraper:
            resp = await scraper.fetch(URL)
        assert resp.json() == {"ok": True}
        assert sleeps == [2]

    async def test_429_backs_off_longer(self, httpx_mock, sleeps):
        httpx_mock.add_response(url=URL, status_code=429)
        httpx_mock.add_response(url=URL, status_code=429)
        httpx_mock.add_response(url=URL, text="ok")
        async with PlainScraper() as scraper:
            resp = await scraper.fetch(URL)
        assert resp.text == "ok"
        assert sleeps == [10, 20]  # base.py:140 -- min(60, 2**attempt * 5)

    async def test_4xx_is_not_retried(self, httpx_mock, sleeps):
        httpx_mock.add_response(url=URL, status_code=404)
        async with PlainScraper() as scraper:
            with pytest.raises(httpx.HTTPStatusError):
                await scraper.fetch(URL)
        assert len(httpx_mock.get_requests(url=URL)) == 1
        assert sleeps == []

    async def test_single_attempt_when_max_retries_is_one(self, httpx_mock, sleeps):
        httpx_mock.add_response(url=URL, status_code=500)
        async with PlainScraper() as scraper:
            scraper.max_retries = 1
            with pytest.raises(httpx.HTTPStatusError):
                await scraper.fetch(URL)
        assert len(httpx_mock.get_requests(url=URL)) == 1
        assert sleeps == []

    async def test_timeout_exhausts_retries_and_propagates(self, httpx_mock, sleeps):
        httpx_mock.add_exception(httpx.ReadTimeout("read timed out"), url=URL, is_reusable=True)
        async with PlainScraper() as scraper:
            with pytest.raises(httpx.ReadTimeout):
                await scraper.fetch(URL)
        assert len(httpx_mock.get_requests(url=URL)) == 3
        assert sleeps == [2, 4]  # base.py:154

    async def test_timeout_then_success(self, httpx_mock, sleeps):
        httpx_mock.add_exception(httpx.ConnectTimeout("connect timed out"), url=URL)
        httpx_mock.add_response(url=URL, text="ok")
        async with PlainScraper() as scraper:
            resp = await scraper.fetch(URL)
        assert resp.text == "ok"
        assert sleeps == [2]

    async def test_final_timeout_message_hides_dart_key(self, httpx_mock):
        leaked = f"https://opendart.fss.or.kr/api/list.json?crtfc_key={SECRET}"
        httpx_mock.add_exception(
            httpx.ConnectTimeout(f"timed out: {leaked}"), url=URL, is_reusable=True
        )
        async with PlainScraper() as scraper:
            scraper.max_retries = 2
            with pytest.raises(httpx.ConnectTimeout) as info:
                await scraper.fetch(URL)
        assert SECRET not in str(info.value)
        assert "crtfc_key=***" in str(info.value)


# --- DART list.json 상태 ----------------------------------------------------------


def _ok(rows, **extra):
    return {"status": "000", "message": "정상", "total_page": 1, "list": rows, **extra}


def _keys(httpx_mock) -> list[str]:
    return [r.url.params["crtfc_key"] for r in httpx_mock.get_requests()]


class TestDartListStatus:
    async def test_no_data_013_is_an_empty_page(self, httpx_mock):
        httpx_mock.add_response(json={"status": "013", "message": "없음", "page_no": 1})
        async with DartScraper("k") as dart:
            payload = await dart.search_disclosures(bgn_de="20261204", end_de="20261204")
        assert payload["status"] == "013"
        assert payload["list"] == []
        assert payload["total_page"] == 0 and payload["total_count"] == 0

    async def test_ok_without_list_gets_empty_list(self, httpx_mock):
        httpx_mock.add_response(json={"status": "000", "message": "정상"})
        async with DartScraper("k") as dart:
            payload = await dart.search_disclosures(bgn_de="20261204", end_de="20261204")
        assert payload["list"] == []

    async def test_quota_on_every_key_tries_each_once(self, httpx_mock):
        for n in (1, 2, 3):
            httpx_mock.add_response(json={"status": "020", "message": f"초과{n}"})
        async with DartScraper(["k1", "k2", "k3"]) as dart:
            with pytest.raises(
                DartQuotaExceededError,
                match=r"all 3 configured DART key\(s\) exhausted daily quota: 020 초과3",
            ):
                await dart.search_disclosures(bgn_de="20261204", end_de="20261204")
        assert _keys(httpx_mock) == ["k1", "k2", "k3"]

    async def test_quota_then_other_error_is_an_api_error(self, httpx_mock):
        httpx_mock.add_response(json={"status": "020", "message": "초과"})
        httpx_mock.add_response(json={"status": "010", "message": "등록되지 않은 키"})
        async with DartScraper(["k1", "k2"]) as dart:
            with pytest.raises(DartAPIError, match="DART API error: 010"):
                await dart.search_disclosures(bgn_de="20261204", end_de="20261204")
        assert _keys(httpx_mock) == ["k1", "k2"]

    async def test_other_error_does_not_try_the_next_key(self, httpx_mock):
        httpx_mock.add_response(json={"status": "100", "message": "필드의 부적절한 값"})
        async with DartScraper(["k1", "k2"]) as dart:
            with pytest.raises(DartAPIError, match="100"):
                await dart.search_disclosures(bgn_de="20261204", end_de="20261204")
        assert _keys(httpx_mock) == ["k1"]  # dart.py:238 -- 020 이 아니면 바로 올린다

    async def test_missing_status_is_an_api_error(self, httpx_mock):
        httpx_mock.add_response(json={"message": "?"})
        async with DartScraper("k") as dart:
            with pytest.raises(DartAPIError, match=r"^DART API error: None \?$"):
                await dart.search_disclosures(bgn_de="20261204", end_de="20261204")

    async def test_all_pages_on_013_is_one_request(self, httpx_mock):
        httpx_mock.add_response(json={"status": "013", "message": "없음"})
        async with DartScraper("k") as dart:
            assert await dart.search_disclosures_all(bgn_de="20261204", end_de="20261204") == []
        assert len(httpx_mock.get_requests()) == 1

    async def test_all_pages_without_total_page_stops_after_first(self, httpx_mock):
        httpx_mock.add_response(json={"status": "000", "list": [{"rcept_no": "1"}]})
        async with DartScraper("k") as dart:
            rows = await dart.search_disclosures_all(bgn_de="20261204", end_de="20261204")
        assert rows == [{"rcept_no": "1"}]
        assert len(httpx_mock.get_requests()) == 1

    async def test_reversed_range_makes_no_request(self, httpx_mock):
        async with DartScraper("k") as dart:
            with pytest.raises(ValueError, match="is after end"):  # 조용한 0건 대신(#56)
                await dart.search_disclosures_range(bgn_de="20261231", end_de="20260101")
        assert httpx_mock.get_requests() == []

    async def test_scrape_maps_null_fields_to_empty(self, httpx_mock):
        row = {
            "rcept_no": "20261204000001", "corp_name": "A", "stock_code": "000001",
            "rcept_dt": "20261204", "report_nm": None, "corp_code": None, "corp_cls": None,
            "rm": None,
        }
        httpx_mock.add_response(json=_ok([row]))
        async with DartScraper("k") as dart:
            [filing] = await dart.scrape_disclosures(bgn_de="20261204", end_de="20261204")
        assert filing.title == filing.disclosure_type == ""
        assert filing.is_correction is False
        assert filing.corp_code == filing.corp_cls == filing.rm == ""
        assert filing.url == DETAIL_URL.format(rcept_no="20261204000001")
        assert filing.published_at == datetime(2026, 12, 4, tzinfo=KST)


class TestDartIOFailures:
    async def test_lenient_scrape_returns_empty_after_server_errors(self, httpx_mock, sleeps):
        httpx_mock.add_response(status_code=500, is_reusable=True)
        async with DartScraper("k") as dart:
            assert await dart.scrape_disclosures(bgn_de="20261204", end_de="20261204") == []
        assert len(httpx_mock.get_requests()) == 3
        assert sleeps == [2, 4]

    async def test_lenient_scrape_returns_empty_after_timeouts(self, httpx_mock):
        httpx_mock.add_exception(httpx.ReadTimeout("timed out"), is_reusable=True)
        async with DartScraper("k") as dart:
            assert await dart.scrape_disclosures(bgn_de="20261204", end_de="20261204") == []
        assert len(httpx_mock.get_requests()) == 3

    async def test_strict_search_raises_timeout(self, httpx_mock):
        httpx_mock.add_exception(httpx.ReadTimeout("timed out"), is_reusable=True)
        async with DartScraper("k") as dart:
            with pytest.raises(httpx.ReadTimeout):
                await dart.search_disclosures(bgn_de="20261204", end_de="20261204")

    async def test_strict_search_raises_after_server_errors(self, httpx_mock):
        httpx_mock.add_response(status_code=503, is_reusable=True)
        async with DartScraper("k") as dart:
            with pytest.raises(httpx.HTTPStatusError):
                await dart.search_disclosures(bgn_de="20261204", end_de="20261204")
        assert len(httpx_mock.get_requests()) == 3


def _status_xml(status: str, message: str, encoding: str = "utf-8") -> bytes:
    return f"<result><status>{status}</status><message>{message}</message></result>".encode(
        encoding
    )


class TestDartZipEndpoints:
    async def test_company_list_no_data_is_an_error(self, httpx_mock):
        httpx_mock.add_response(content=_status_xml("013", "없음"))
        async with DartScraper("k") as dart:
            with pytest.raises(DartAPIError, match="corpCode error: 013 no data"):
                await dart.fetch_companies()

    async def test_non_xml_error_page_is_an_api_error(self, httpx_mock):
        httpx_mock.add_response(content=b"<html><body>maintenance</body></html>")
        async with DartScraper("k") as dart:
            with pytest.raises(DartAPIError, match=r"DART document error: \?"):
                await dart.fetch_document("20261204000001")

    async def test_cp949_error_message_is_decoded(self, httpx_mock):
        httpx_mock.add_response(content=_status_xml("010", "등록되지 않은 키", "cp949"))
        async with DartScraper("k") as dart:
            with pytest.raises(DartAPIError, match="010 등록되지 않은 키"):
                await dart.fetch_document("20261204000001")

    async def test_document_skips_directories_and_decodes_cp949(self, httpx_mock):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("sub/", b"")
            archive.writestr(
                "sub/a.xml", "<html><body><p>공시 본문</p></body></html>".encode("cp949")
            )
        httpx_mock.add_response(content=buffer.getvalue())
        async with DartScraper("k") as dart:
            docs = await dart.fetch_document("20261204000001")
        assert [d.filename for d in docs] == ["sub/a.xml"]
        assert docs[0].rcept_no == "20261204000001"
        assert docs[0].text == "공시 본문"


class TestDartKeyRotation:
    """키 회전 규칙은 ``list.json`` 과 zip API(``document.xml``·``corpCode.xml``)가 같다."""

    @pytest.mark.parametrize(
        "call",
        [
            lambda dart: dart.search_disclosures(bgn_de="20261204", end_de="20261204"),
            lambda dart: dart.fetch_document("20261204000001"),
            lambda dart: dart.fetch_companies(),
        ],
        ids=["list", "document", "corpCode"],
    )
    async def test_no_keys_is_a_quota_error_without_request(self, httpx_mock, call):
        async with DartScraper([]) as dart:
            with pytest.raises(DartQuotaExceededError, match="^no DART API key configured$"):
                await call(dart)
        assert httpx_mock.get_requests() == []

    async def test_zip_quota_on_every_key_tries_each_once(self, httpx_mock):
        for n in (1, 2):
            httpx_mock.add_response(content=_status_xml("020", f"초과{n}"))
        async with DartScraper(["k1", "k2"]) as dart:
            with pytest.raises(
                DartQuotaExceededError,
                match=r"^all 2 configured DART key\(s\) exhausted daily quota: 020 초과2$",
            ):
                await dart.fetch_document("20261204000001")
        assert _keys(httpx_mock) == ["k1", "k2"]

    async def test_zip_quota_then_other_error_is_an_api_error(self, httpx_mock):
        httpx_mock.add_response(content=_status_xml("020", "초과"))
        httpx_mock.add_response(content=_status_xml("010", "등록되지 않은 키"))
        async with DartScraper(["k1", "k2"]) as dart:
            with pytest.raises(DartAPIError, match="^DART corpCode error: 010 등록되지 않은 키$"):
                await dart.fetch_companies()
        assert _keys(httpx_mock) == ["k1", "k2"]

    async def test_zip_other_error_does_not_try_the_next_key(self, httpx_mock):
        httpx_mock.add_response(content=_status_xml("100", "부적절한 값"))
        async with DartScraper(["k1", "k2"]) as dart:
            with pytest.raises(DartAPIError, match="^DART document error: 100 부적절한 값$"):
                await dart.fetch_document("20261204000001")
        assert _keys(httpx_mock) == ["k1"]

    async def test_quota_then_no_data_is_an_empty_result(self, httpx_mock):
        httpx_mock.add_response(json={"status": "020", "message": "초과"})
        httpx_mock.add_response(json={"status": "013", "message": "없음"})
        httpx_mock.add_response(content=_status_xml("020", "초과"))
        httpx_mock.add_response(content=_status_xml("013", "없음"))
        async with DartScraper(["k1", "k2"]) as dart:
            payload = await dart.search_disclosures(bgn_de="20261204", end_de="20261204")
            assert payload["list"] == [] and payload["total_page"] == 0
            assert await dart.fetch_document("20261204000001") == []
        # 요청마다 시작 키가 한 칸 옮겨 가고, 두 키를 한 번씩만 쓴다.
        assert _keys(httpx_mock) == ["k1", "k2", "k2", "k1"]

    async def test_cursor_carries_across_calls_and_endpoints(self, httpx_mock):
        httpx_mock.add_response(json=_ok([]))
        httpx_mock.add_response(content=_status_xml("013", "없음"))
        httpx_mock.add_response(json=_ok([]))
        httpx_mock.add_response(json=_ok([]))
        async with DartScraper(["k1", "k2", "k3"]) as dart:
            await dart.search_disclosures(bgn_de="20261204", end_de="20261204")
            await dart.fetch_document("20261204000001")
            await dart.search_disclosures(bgn_de="20261204", end_de="20261204")
            await dart.search_disclosures(bgn_de="20261204", end_de="20261204")
        assert _keys(httpx_mock) == ["k1", "k2", "k3", "k1"]

    async def test_request_params(self, httpx_mock):
        httpx_mock.add_response(json=_ok([]))
        httpx_mock.add_response(json=_ok([]))
        httpx_mock.add_response(content=_status_xml("013", "없음"))
        async with DartScraper("k") as dart:
            await dart.search_disclosures(bgn_de="20261201", end_de="20261204")
            await dart.search_disclosures(
                bgn_de="20261201", end_de="20261204", corp_cls="K", page_no=3, page_count=10,
                corp_code="00126380",
            )
            await dart.fetch_document("20261204000001")
        plain, narrowed, document = (dict(r.url.params) for r in httpx_mock.get_requests())
        assert plain == {
            "crtfc_key": "k", "bgn_de": "20261201", "end_de": "20261204",
            "page_no": "1", "page_count": "100",
        }
        assert narrowed == {
            "crtfc_key": "k", "bgn_de": "20261201", "end_de": "20261204",
            "page_no": "3", "page_count": "10", "corp_cls": "K", "corp_code": "00126380",
        }
        assert document == {"crtfc_key": "k", "rcept_no": "20261204000001"}


class TestQuarterRangesEdges:
    def test_leap_year_february_end(self):
        assert quarter_ranges("20231130", "20240630") == [
            ("20231130", "20240228"),  # 11/30 + 3개월 = 2/29(윤년 말일) → 하루 전
            ("20240229", "20240528"),
            ("20240529", "20240630"),
        ]

    def test_common_year_february_end(self):
        assert quarter_ranges("20221130", "20230301") == [
            ("20221130", "20230227"),
            ("20230228", "20230301"),
        ]

    def test_year_rollover(self):
        assert quarter_ranges("20261101", "20270131") == [("20261101", "20270131")]

    def test_thirty_first_into_thirty_day_month(self):
        assert quarter_ranges("20260831", "20261130") == [
            ("20260831", "20261129"),
            ("20261130", "20261130"),
        ]

    def test_ranges_are_contiguous_for_every_start_day_of_a_leap_year(self):
        def parse(text: str) -> date:
            return datetime.strptime(text, "%Y%m%d").date()

        day = date(2024, 1, 1)
        while day.year == 2024:
            start = day.strftime("%Y%m%d")
            ranges = quarter_ranges(start, "20251231")
            assert ranges[0][0] == start and ranges[-1][1] == "20251231"
            for bgn, end in ranges:
                # 달력 3개월 - 1일 은 길어야 91일(7~9월 92일 - 1).
                span = parse(end) - parse(bgn)
                assert timedelta(0) <= span <= timedelta(days=91), (start, bgn, end)
            for (_, prev_end), (next_bgn, _) in zip(ranges, ranges[1:]):
                gap = parse(next_bgn) - parse(prev_end)
                assert gap == timedelta(days=1), (start, prev_end, next_bgn)
            day += timedelta(days=1)

    def test_rejects_dashed_dates(self):
        with pytest.raises(ValueError):
            quarter_ranges("2026-01-01", "2026-03-31")


# --- 네이버 검색 -------------------------------------------------------------------


def _naver_item(n: int, pub: str = "Thu, 26 Nov 2026 10:00:00 +0900") -> dict:
    return {
        "title": f"기사 {n}",
        "link": f"https://n.news.naver.com/a/{n}",
        "originallink": f"https://press.example/{n}",
        "description": "",
        "pubDate": pub,
    }


class TestNaverArguments:
    @pytest.mark.parametrize(
        ("kwargs", "match"),
        [
            ({"display": 0}, r"display must be 1\.\.100 \(got 0\)"),
            ({"display": -5}, "display must be"),
            ({"start": 0}, r"start must be 1\.\.1000 \(got 0\)"),
            ({"sort": ""}, "sort must be one of"),
        ],
    )
    async def test_out_of_range_rejected_without_request(self, httpx_mock, kwargs, match):
        async with NaverNewsScraper("cid", "cs") as naver:
            with pytest.raises(ValueError, match=match):
                await naver.search_news_page("코스피", **kwargs)
        assert httpx_mock.get_requests() == []

    @pytest.mark.parametrize("query", ["", "   ", "\t\n", None])
    async def test_blank_query_rejected(self, httpx_mock, query):
        async with NaverNewsScraper("cid", "cs") as naver:
            with pytest.raises(ValueError, match="query must not be empty"):
                await naver.search_news_page(query)
        assert httpx_mock.get_requests() == []

    async def test_inclusive_upper_bounds_are_sent(self, httpx_mock):
        httpx_mock.add_response(url=NAVER_URL, json={"total": 0, "items": []})
        async with NaverNewsScraper("cid", "cs") as naver:
            payload = await naver.search_news_page(
                "코스피", display=100, start=1000, sort="sim"
            )
        assert payload["items"] == []
        params = httpx_mock.get_request().url.params
        assert (params["display"], params["start"], params["sort"]) == ("100", "1000", "sim")

    @pytest.mark.parametrize("limit", [0, -1, 1100])
    async def test_search_limit_bounds(self, httpx_mock, limit):
        async with NaverNewsScraper("cid", "cs") as naver:
            with pytest.raises(ValueError, match=r"limit must be 1\.\.1099"):
                await naver.search_news("코스피", limit=limit)
        assert httpx_mock.get_requests() == []

    async def test_limit_one_asks_for_one(self, httpx_mock):
        httpx_mock.add_response(url=NAVER_URL, json={"items": [_naver_item(1)]})
        async with NaverNewsScraper("cid", "cs") as naver:
            articles = await naver.search_news("코스피", limit=1)
        assert len(articles) == 1
        assert httpx_mock.get_request().url.params["display"] == "1"


class TestNaverResponses:
    @pytest.mark.parametrize("body", [{"total": 0}, [], {"items": None}])
    async def test_unexpected_payload_raises(self, httpx_mock, body):
        httpx_mock.add_response(url=NAVER_URL, json=body)
        async with NaverNewsScraper("cid", "cs") as naver:
            with pytest.raises(NaverAPIError, match="unexpected payload"):
                await naver.search_news_page("코스피")

    async def test_server_error_after_retries_has_no_key_hint(self, httpx_mock, sleeps):
        httpx_mock.add_response(
            url=NAVER_URL, status_code=500,
            json={"errorCode": "SE99", "errorMessage": "System Error"}, is_reusable=True,
        )
        async with NaverNewsScraper("cid", "cs") as naver:
            with pytest.raises(NaverAPIError) as info:
                await naver.search_news_page("코스피")
        assert (info.value.status_code, info.value.code) == (500, "SE99")
        assert str(info.value) == "Naver search API 500 SE99: System Error"
        assert len(httpx_mock.get_requests()) == 3
        assert sleeps == [2, 4]

    async def test_non_json_error_body_uses_reason_phrase(self, httpx_mock):
        httpx_mock.add_response(url=NAVER_URL, status_code=400, content=b"oops")
        async with NaverNewsScraper("cid", "cs") as naver:
            with pytest.raises(NaverAPIError) as info:
                await naver.search_news_page("코스피")
        assert info.value.code == ""
        assert str(info.value) == "Naver search API 400 : Bad Request"

    async def test_timeout_is_not_turned_into_api_error(self, httpx_mock):
        httpx_mock.add_exception(
            httpx.ReadTimeout("timed out"), url=NAVER_URL, is_reusable=True
        )
        async with NaverNewsScraper("cid", "cs") as naver:
            with pytest.raises(httpx.ReadTimeout):
                await naver.search_news_page("코스피")
        assert len(httpx_mock.get_requests()) == 3

    async def test_items_without_title_url_or_date_are_dropped(self, httpx_mock):
        items = [
            {**_naver_item(1), "title": "정상 <b>기사</b>"},
            {**_naver_item(2), "title": ""},
            {**_naver_item(3), "pubDate": "not a date"},
            {"title": "링크 없음", "pubDate": "Thu, 26 Nov 2026 10:00:00 +0900"},
            {
                "title": "원문만", "originallink": "https://press.example/5",
                "pubDate": "Thu, 26 Nov 2026 11:00:00 +0900",
            },
        ]
        httpx_mock.add_response(url=NAVER_URL, json={"items": items})
        async with NaverNewsScraper("cid", "cs") as naver:
            articles = await naver.search_news("코스피")
        assert [a.title for a in articles] == ["원문만", "정상 기사"]
        assert articles[0].url == articles[0].original_url == "https://press.example/5"

    def test_helpers_tolerate_missing_values(self):
        assert clean_text(None) == ""
        assert clean_text("  <b>A</b> &amp; B ") == "A & B"
        assert parse_pub_date(None) is None
        assert parse_pub_date("") is None
        assert parse_pub_date("garbage") is None
        utc = parse_pub_date("Thu, 26 Nov 2026 10:49:41 +0000")
        assert (utc.hour, utc.utcoffset()) == (19, KST_OFFSET)
        naive = parse_pub_date("Thu, 26 Nov 2026 10:49:41")  # 오프셋 없으면 KST 로 본다
        assert (naive.hour, naive.utcoffset()) == (10, KST_OFFSET)


# --- 연합뉴스 RSS ------------------------------------------------------------------


def _rss(*items: str) -> bytes:
    body = "".join(items)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel>'
        f"<title>연합뉴스</title>{body}</channel></rss>"
    ).encode()


ITEM = (
    "<item><title>A사[0193K0] 상승</title>"
    "<link>https://www.yna.co.kr/view/AKR20261126000100001</link>"
    "<description>B사[0193K0], C사[005930]</description>"
    "<dc:creator>증권부</dc:creator>"
    "<pubDate>Thu, 26 Nov 2026 19:49:41 +0900</pubDate></item>"
)


class TestYonhapFeedShape:
    def test_empty_channel_is_no_articles(self):
        assert YonhapScraper().parse_feed(_rss(), NewsCategory.MARKET) == []

    @pytest.mark.parametrize(
        ("xml", "match"),
        [
            (b"<rss><channel><item>", "not valid XML"),
            (b"not xml at all", "not valid XML"),
            (b"<rss></rss>", "unexpected Yonhap RSS root <rss>"),
            (b"<html><body>error</body></html>", "unexpected Yonhap RSS root <html>"),
            (b"<feed><entry/></feed>", "unexpected Yonhap RSS root <feed>"),
        ],
    )
    def test_malformed_feeds_raise_feed_error(self, xml, match):
        with pytest.raises(YonhapFeedError, match=match):
            YonhapScraper().parse_feed(xml, NewsCategory.MARKET)

    def test_items_missing_fields_are_skipped_and_guid_is_fallback(self):
        xml = _rss(
            ITEM,
            "<item><title>guid 만</title><guid>https://www.yna.co.kr/view/AKR2</guid>"
            "<pubDate>Thu, 26 Nov 2026 18:00:00 +0900</pubDate></item>",
            "<item><title>날짜 깨짐</title><link>https://www.yna.co.kr/view/AKR3</link>"
            "<pubDate>yesterday</pubDate></item>",
            "<item><link>https://www.yna.co.kr/view/AKR4</link>"
            "<pubDate>Thu, 26 Nov 2026 18:00:00 +0900</pubDate></item>",
            "<item><title>뷰 아님</title><link>https://www.yna.co.kr/other/page</link>"
            "<pubDate>Thu, 26 Nov 2026 17:00:00 +0900</pubDate></item>",
        )
        articles = YonhapScraper().parse_feed(xml, NewsCategory.ECONOMY)
        assert [a.title for a in articles] == ["A사[0193K0] 상승", "guid 만", "뷰 아님"]
        first, guid_only, no_view = articles
        assert first.tickers == ["0193K0", "005930"]
        assert first.author == "증권부"
        assert first.news_id == "AKR20261126000100001"
        assert guid_only.url == "https://www.yna.co.kr/view/AKR2"
        assert guid_only.news_id == "AKR2"
        assert no_view.news_id == "" and no_view.author == ""
        assert all(a.category is NewsCategory.ECONOMY for a in articles)

    def test_extract_tickers_shape_rules(self):
        # 숫자로 시작하는 대문자 영숫자 6자리만(yonhap.py:48), 처음 나온 순서·중복 없이.
        text = "[A05930] [01234] [0193k0] [1234567] [123456] x[0193K0] [123456]"
        assert extract_tickers(text) == ["123456", "0193K0"]
        assert extract_tickers() == []
        assert extract_tickers("", "삼성전자[005930]") == ["005930"]

    def test_parse_rss_date_edges(self):
        assert parse_rss_date(None) is None
        assert parse_rss_date("") is None
        assert parse_rss_date("yesterday") is None
        utc = parse_rss_date("Thu, 26 Nov 2026 10:49:41 +0000")
        assert (utc.hour, utc.utcoffset()) == (19, KST_OFFSET)
        naive = parse_rss_date("Thu, 26 Nov 2026 10:49:41")
        assert (naive.hour, naive.utcoffset()) == (10, KST_OFFSET)


class TestYonhapIO:
    async def test_server_error_strict_raises_after_retries(self, httpx_mock, sleeps):
        httpx_mock.add_response(url=YNA_MARKET, status_code=503, is_reusable=True)
        async with YonhapScraper() as yna:
            with pytest.raises(httpx.HTTPStatusError):
                await yna.scrape_news(strict=True)
        assert len(httpx_mock.get_requests(url=YNA_MARKET)) == 3
        assert sleeps == [2, 4]

    async def test_lenient_keeps_other_feeds_when_one_times_out(self, httpx_mock):
        httpx_mock.add_exception(
            httpx.ReadTimeout("timed out"), url=YNA_MARKET, is_reusable=True
        )
        httpx_mock.add_response(url=YNA_ECONOMY, content=_rss(ITEM))
        async with YonhapScraper() as yna:
            articles = await yna.scrape_news(["market", "economy"])
        assert [a.category for a in articles] == [NewsCategory.ECONOMY]
        assert len(httpx_mock.get_requests(url=YNA_MARKET)) == 3

    async def test_empty_feed_strict_is_empty_not_error(self, httpx_mock):
        httpx_mock.add_response(url=YNA_MARKET, content=_rss())
        async with YonhapScraper() as yna:
            assert await yna.scrape_news(strict=True) == []

    async def test_no_feeds_means_no_requests(self, httpx_mock):
        async with YonhapScraper() as yna:
            assert await yna.scrape_news([]) == []
        assert httpx_mock.get_requests() == []

    async def test_fetch_feed_rejects_unknown_name_before_request(self, httpx_mock):
        async with YonhapScraper() as yna:
            with pytest.raises(ValueError, match="unknown Yonhap feed 'sports'"):
                await yna.fetch_feed("sports")
        assert httpx_mock.get_requests() == []
