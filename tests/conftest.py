"""여러 테스트 파일이 같이 쓰는 목 응답: DART·연합뉴스 RSS·네이버 검색."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

import httpx
import pytest

from krx_news_client import NaverNewsScraper, YonhapScraper
from krx_news_client.scrapers.base import BaseScraper

FIXTURES = Path(__file__).resolve().parent / "fixtures"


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


