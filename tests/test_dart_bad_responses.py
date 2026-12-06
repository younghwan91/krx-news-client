"""DART 점검 페이지·깨진 zip 이 ``DartAPIError`` 로 나오는지(#55)."""

from __future__ import annotations

import io
import re
import zipfile

import pytest

from krx_news_client import DartScraper
from krx_news_client.cli import main
from krx_news_client.scrapers.dart import DartAPIError, parse_corp_code_xml
from tests.conftest import CORP_CODE_URL

LIST_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*")
DOC_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/document\.xml.*")
MAINTENANCE = "<html><body>시스템 점검 중입니다</body></html>".encode()


def _empty_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w"):
        pass
    return buffer.getvalue()


def _truncated_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("a.xml", "<result>" + "x" * 5000 + "</result>")
    return buffer.getvalue()[:60]  # 중앙 디렉터리까지 잘린 전송


def _maintenance(httpx_mock, url):
    httpx_mock.add_response(
        url=url, content=MAINTENANCE, headers={"content-type": "text/html; charset=utf-8"},
        is_reusable=True,
    )


async def test_list_json_html_is_an_api_error(httpx_mock):
    _maintenance(httpx_mock, LIST_URL)
    async with DartScraper("k") as dart:
        with pytest.raises(DartAPIError, match="non-JSON .*text/html"):
            await dart.search_disclosures(bgn_de="20261204", end_de="20261204")


async def test_list_json_array_is_an_api_error(httpx_mock):
    httpx_mock.add_response(url=LIST_URL, json=[1, 2])
    async with DartScraper("k") as dart:
        with pytest.raises(DartAPIError, match="not a JSON object"):
            await dart.search_disclosures(bgn_de="20261204", end_de="20261204")


async def test_lenient_scrape_still_logs_and_returns(httpx_mock):
    _maintenance(httpx_mock, LIST_URL)
    async with DartScraper("k") as dart:
        assert await dart.scrape_disclosures(bgn_de="20261204", end_de="20261204") == []


def test_cli_dart_maintenance_exits_1_not_2(httpx_mock, monkeypatch, capsys):
    monkeypatch.setenv("DART_API_KEY", "k")
    _maintenance(httpx_mock, LIST_URL)
    assert main(["dart"], out=io.StringIO()) == 1  # 2 는 "잘못된 인자"
    assert "non-JSON" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("content", "match"), [(_truncated_zip(), "broken"), (_empty_zip(), "empty")]
)
def test_parse_corp_code_xml_bad_zip(content, match):
    with pytest.raises(DartAPIError, match=match):
        parse_corp_code_xml(content)


def test_parse_corp_code_xml_broken_xml():
    with pytest.raises(DartAPIError, match="XML is broken"):
        parse_corp_code_xml(b"<result><list><corp_code>001")


@pytest.mark.parametrize(
    ("content", "match"), [(_truncated_zip(), "broken"), (_empty_zip(), "empty")]
)
async def test_company_list_bad_zip(httpx_mock, content, match):
    httpx_mock.add_response(url=CORP_CODE_URL, content=content)
    async with DartScraper("k") as dart:
        with pytest.raises(DartAPIError, match=match):
            await dart.fetch_companies()


@pytest.mark.parametrize(
    ("content", "match"), [(_truncated_zip(), "broken"), (_empty_zip(), "empty")]
)
async def test_document_bad_zip(httpx_mock, content, match):
    httpx_mock.add_response(url=DOC_URL, content=content)
    async with DartScraper("k") as dart:
        with pytest.raises(DartAPIError, match=match):
            await dart.fetch_document("20261204000001")


def test_cli_doc_broken_zip_exits_1(httpx_mock, monkeypatch, capsys):
    monkeypatch.setenv("DART_API_KEY", "k")
    httpx_mock.add_response(url=DOC_URL, content=_truncated_zip())
    assert main(["doc", "20261204000001"], out=io.StringIO()) == 1
    assert "broken" in capsys.readouterr().err
