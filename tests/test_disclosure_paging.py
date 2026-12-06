"""``recent_disclosures`` 가 ``limit`` 을 채우면 남은 페이지를 받지 않는지(#58).

DART ``list.json`` 은 접수일 내림차순이지만 같은 날 안에서는 접수번호 순서가 아니다
(2026-12-07 실제 요청으로 확인). 그래서 ``limit`` 번째 공시의 날짜가 끝난 뒤에야 멈춘다.
"""

from __future__ import annotations

import re

import pytest

from krx_news_client import DartScraper
from krx_news_client.queries import recent_disclosures

D, D_1 = "20261204", "20261203"


def _row(no: str, title: str = "주요사항보고서(유상증자결정)") -> dict[str, str]:
    return {
        "corp_code": "00126380", "corp_name": "삼성전자", "stock_code": "005930",
        "corp_cls": "Y", "report_nm": title, "rcept_no": no, "rcept_dt": no[:8], "rm": "",
    }


def _pages(httpx_mock, pages: list[list[dict[str, str]]]) -> None:
    for number, rows in enumerate(pages, start=1):
        httpx_mock.add_response(
            url=re.compile(rf"https://opendart\.fss\.or\.kr/api/list\.json\?.*page_no={number}&.*"),
            json={"status": "000", "message": "정상", "total_page": len(pages), "list": rows},
            is_optional=True,
        )


def _pages_requested(httpx_mock) -> list[str]:
    return [r.url.params["page_no"] for r in httpx_mock.get_requests()]


PAGES = [
    [_row(f"{D}000005"), _row(f"{D}000001")],
    [_row(f"{D}000009"), _row(f"{D_1}000007")],  # 같은 날 더 큰 접수번호가 뒤 페이지에
    [_row(f"{D_1}000003"), _row(f"{D_1}000002")],
    [_row(f"{D_1}000001")],
]


async def test_stops_once_the_boundary_day_is_over(httpx_mock):
    _pages(httpx_mock, PAGES)
    async with DartScraper("k") as dart:
        found = await recent_disclosures(dart, days=1, limit=2)
    assert [d.rcept_no for d in found] == [f"{D}000009", f"{D}000005"]
    assert _pages_requested(httpx_mock) == ["1", "2"]  # 3·4쪽은 결과를 바꾸지 못한다


async def test_keeps_paging_while_filters_drop_rows(httpx_mock):
    # 정정 공시는 기본으로 빠진다 -- 걸러진 뒤 limit 건이 될 때까지 받는다.
    pages = [
        [_row(f"{D}000005", "[기재정정]사업보고서"), _row(f"{D}000004", "[기재정정]사업보고서")],
        [_row(f"{D}000003"), _row(f"{D_1}000002")],
        [_row(f"{D_1}000001")],
    ]
    _pages(httpx_mock, pages)
    async with DartScraper("k") as dart:
        found = await recent_disclosures(dart, days=1, limit=2)
    assert [d.rcept_no for d in found] == [f"{D}000003", f"{D_1}000002"]
    assert _pages_requested(httpx_mock) == ["1", "2", "3"]


@pytest.mark.parametrize("limit", [None, 50])
async def test_fetches_every_page_when_limit_is_not_reached(httpx_mock, limit):
    _pages(httpx_mock, PAGES)
    async with DartScraper("k") as dart:
        found = await recent_disclosures(dart, days=1, limit=limit)
    assert len(found) == 7
    assert _pages_requested(httpx_mock) == ["1", "2", "3", "4"]


async def test_scrape_disclosures_stop_when_hook(httpx_mock):
    _pages(httpx_mock, PAGES)
    seen: list[int] = []

    def stop_when(found):
        seen.append(len(found))
        return len(found) >= 4

    async with DartScraper("k") as dart:
        rows = await dart.scrape_disclosures(bgn_de=D_1, end_de=D, stop_when=stop_when)
    assert len(rows) == 4 and seen == [2, 4]
    assert _pages_requested(httpx_mock) == ["1", "2"]
