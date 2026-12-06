"""전 종목 공시 경로도 접수번호로 중복을 걷어내는지(#60).

DART 를 페이지로 넘기는 사이 새 공시가 접수되면 앞 페이지 끝의 공시가 다음 페이지
처음으로 밀려 두 번 온다. 백테스트 입력에 이벤트가 하나 더 생기면 안 된다.
"""

from __future__ import annotations

import re

import pytest

from krx_news_client import DartScraper
from krx_news_client.queries import recent_disclosures

D = "20261204"


def _row(no: str, code: str = "005930") -> dict[str, str]:
    return {
        "corp_code": "00126380", "corp_name": "삼성전자", "stock_code": code, "corp_cls": "Y",
        "report_nm": "주요사항보고서(자기주식취득결정)", "rcept_no": no, "rcept_dt": no[:8],
        "rm": "",
    }


@pytest.fixture
def shifted_pages(httpx_mock):
    pages = [
        [_row(f"{D}000009"), _row(f"{D}000008")],
        [_row(f"{D}000008"), _row(f"{D}000007")],  # 000008 이 밀려 두 번 온다
    ]
    for number, rows in enumerate(pages, start=1):
        httpx_mock.add_response(
            url=re.compile(rf"https://opendart\.fss\.or\.kr/api/list\.json\?.*page_no={number}&.*"),
            json={"status": "000", "message": "정상", "total_page": 2, "list": rows},
        )
    return httpx_mock


@pytest.mark.parametrize("limit", [None, 10])
async def test_whole_market_path_drops_repeated_receipts(shifted_pages, limit):
    async with DartScraper("k") as dart:
        found = await recent_disclosures(dart, days=0, limit=limit)
    assert [d.rcept_no for d in found] == [f"{D}000009", f"{D}000008", f"{D}000007"]
