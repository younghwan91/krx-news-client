"""여러 테스트 파일이 같이 쓰는 목 응답: DART·연합뉴스 RSS·네이버 검색."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import httpx
import pytest

from krx_news_client import NaverNewsScraper, YonhapScraper
from krx_news_client.scrapers.base import BaseScraper

FIXTURES = Path(__file__).resolve().parent / "fixtures"
CORP_CODE_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/corpCode\.xml.*")

#: DART 고유번호 목록(corpCode.xml) 축소판: (corp_code, 회사명, 영문명, 종목코드, 수정일).
#: 삼성물산은 실제처럼 옛 법인(2017-06-30)과 현재 법인이 같은 이름이다. 동명A 는 수정일까지
#: 같아 고를 수 없는 경우, 다코는 비상장(종목코드 공백)이다. SIMPAC 은 종목코드처럼
#: 6자리 영숫자지만 회사명이다.
CORP_ROWS = [
    ("00126380", "삼성전자", "SAMSUNG ELECTRONICS CO,.LTD", "005930", "20260101"),
    ("00164779", "SK하이닉스", "SK hynix Inc.", "000660", "20260101"),
    ("00164742", "현대자동차", "HYUNDAI MOTOR CO", "005380", "20261201"),
    ("00126229", "삼성물산", "SAMSUNG C&T CORP", "000830", "20170630"),
    ("00149655", "삼성물산", "SAMSUNG C&T CORPORATION", "028260", "20260323"),
    ("00100001", "KS인더스트리", "KS INDUSTRY", "101000", "20260101"),
    ("00100002", "동명A", "", "111110", "20250101"),
    ("00100003", "동명A", "", "222220", "20250101"),
    ("00434003", "다코", "Daco corporation", " ", "20170630"),
    ("00138260", "SIMPAC", "SIMPACInc", "009160", "20230109"),  # 실제 상장사, 6자리 영문 이름
]


def corp_code_zip(rows=CORP_ROWS) -> bytes:
    items = "".join(
        f"<list><corp_code>{c}</corp_code><corp_name>{escape(n)}</corp_name>"
        f"<corp_eng_name>{escape(e)}</corp_eng_name><stock_code>{s}</stock_code>"
        f"<modify_date>{m}</modify_date></list>"
        for c, n, e, s, m in rows
    )
    return _zip("CORPCODE.xml", f'<?xml version="1.0" encoding="UTF-8"?><result>{items}</result>')


@pytest.fixture(autouse=True)
def _fresh_company_cache():
    # 회사 목록은 프로세스 메모리에 하루 캐시된다. 테스트끼리 새지 않게 비운다.
    from krx_news_client import companies

    companies.clear_cache()
    yield
    companies.clear_cache()


def _dart_rows():
    def row(no, corp, code, title):
        return {
            "corp_code": "00126380", "corp_name": corp, "stock_code": code, "corp_cls": "Y",
            "report_nm": title, "rcept_no": no, "rcept_dt": "20261125", "rm": "",
        }

    return [
        row("20261125000001", "삼성전자", "005930", "[기재정정]주요사항보고서"),
        row("20261125000002", "삼성전자", "005930", "현금ㆍ현물배당결정"),
        row("20261125000003", "SK하이닉스", "000660", "단일판매ㆍ공급계약체결"),
    ]


def _zip(name: str, body: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(name, body.encode())
    return buffer.getvalue()


def _naver_search(request: httpx.Request) -> httpx.Response:
    payload = json.loads((FIXTURES / "naver_news.json").read_text(encoding="utf-8"))
    start = int(request.url.params["start"])
    display = int(request.url.params["display"])
    items = payload["items"][start - 1 : start - 1 + display]
    return httpx.Response(200, json={**payload, "items": items})


@pytest.fixture
def mocked_sources(httpx_mock, monkeypatch):
    for cls in (BaseScraper, YonhapScraper, NaverNewsScraper):
        monkeypatch.setattr(cls, "min_delay", 0)
        monkeypatch.setattr(cls, "max_delay", 0)
    monkeypatch.setenv("DART_API_KEY", "test-key")
    monkeypatch.setenv("NAVER_CLIENT_ID", "test-id")
    monkeypatch.setenv("NAVER_CLIENT_SECRET", "test-secret")
    httpx_mock.add_response(
        url=re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*"),
        json={"status": "000", "message": "정상", "total_page": 1, "list": _dart_rows()},
        is_reusable=True,
        is_optional=True,
    )
    httpx_mock.add_response(
        url=re.compile(r"https://opendart\.fss\.or\.kr/api/document\.xml.*"),
        content=_zip("doc.xml", "<html><body><p>배당 결정</p></body></html>"),
        is_reusable=True,
        is_optional=True,
    )
    httpx_mock.add_response(
        url=CORP_CODE_URL, content=corp_code_zip(), is_reusable=True, is_optional=True
    )
    httpx_mock.add_response(
        url=re.compile(r"https://www\.yna\.co\.kr/rss/[a-z]+\.xml"),
        content=(FIXTURES / "yonhap_market.xml").read_bytes(),
        is_reusable=True,
        is_optional=True,
    )
    httpx_mock.add_callback(
        _naver_search,
        url=re.compile(r"https://openapi\.naver\.com/v1/search/news\.json.*"),
        is_reusable=True,
        is_optional=True,
    )
    return httpx_mock


