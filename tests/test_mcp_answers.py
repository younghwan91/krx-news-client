"""MCP 도구가 모델을 틀린 답으로 이끌지 않는가, 첫 사용자가 붙여 넣을 명령이 도는가."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from krx_news_client import DartAPIError, DartScraper
from krx_news_client.companies import check_ticker
from tests.conftest import CORP_CODE_URL, corp_code_zip

LIST_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*")
ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def call():
    pytest.importorskip("mcp")
    from mcp import Client

    from krx_news_client.mcp_server import build_server

    async def _call(name: str, **arguments):
        # 실제 클라이언트 세션을 거친다: 오류가 결과(is_error)로 바뀌는 곳까지 본다.
        async with Client(build_server(lambda: DartScraper("k"))) as client:
            return await client.call_tool(name, arguments)

    return _call


def _filings(httpx_mock, titles: list[str]) -> None:
    rows = [
        {
            "rcept_no": f"20261223{n:06d}", "rcept_dt": "20261223", "corp_name": "삼성전자",
            "corp_code": "00126380", "stock_code": "005930", "corp_cls": "Y", "report_nm": title,
        }
        for n, title in enumerate(titles, start=1)
    ]
    payload = {"status": "000", "message": "정상", "total_page": 1, "list": rows}
    httpx_mock.add_response(url=LIST_URL, json=payload, is_reusable=True)
    httpx_mock.add_response(
        url=CORP_CODE_URL, content=corp_code_zip(), is_reusable=True, is_optional=True
    )


def _text(result) -> str:
    return "\n".join(block.text for block in result.content)


@pytest.mark.parametrize(
    ("tool", "arguments", "bad"),
    [
        ("recent_disclosures", {"days": 7, "tickers": ["005380"]}, "tickers"),
        ("read_disclosure", {"rcept_no": "20261223000001", "maxChars": 50}, "maxChars"),
    ],
)
async def test_unknown_arguments_are_refused(call, httpx_mock, tool, arguments, bad):
    result = await call(tool, **arguments)
    assert result.is_error and f"unknown argument(s) {bad}" in _text(result)
    assert not httpx_mock.get_requests()


async def test_whole_market_range_error_names_the_real_argument(call):
    result = await call("recent_disclosures", days=30)
    assert result.is_error and "pass ticker" in _text(result)


async def test_empty_result_says_so_and_mentions_corrections(call, httpx_mock):
    _filings(httpx_mock, ["[기재정정]유상증자결정"])
    result = await call("recent_disclosures", ticker="005930", keyword="유상증자")
    assert result.structured_content == {"result": []}
    assert "No filings match" in _text(result) and "include_corrections=true" in _text(result)
    result = await call("recent_disclosures", ticker="005930", include_corrections=True)
    assert len(result.structured_content["result"]) == 1


async def test_truncated_rows_are_announced(call, httpx_mock):
    _filings(httpx_mock, [f"공시 {n}" for n in range(5)])
    cut = await call("recent_disclosures", ticker="005930", limit=4)
    assert len(cut.structured_content["result"]) == 4
    assert "more match" in _text(cut)
    whole = await call("recent_disclosures", ticker="005930", limit=5)
    assert [json.loads(b.text) for b in whole.content] == whole.structured_content["result"]


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        ("recent_disclosures", {"limit": 0}),
        ("recent_disclosures", {"limit": 201}),
        ("read_disclosure", {"rcept_no": "20261223000001", "max_chars": 100_001}),
    ],
)
async def test_limits_are_checked_before_any_request(call, httpx_mock, tool, arguments):
    result = await call(tool, **arguments)
    assert result.is_error and "must be" in _text(result)
    assert not httpx_mock.get_requests()


@pytest.mark.parametrize(("status", "hint"), [("010", "krx-news doctor"), ("014", "retry later")])
async def test_dart_errors_say_what_to_do(httpx_mock, status, hint):
    httpx_mock.add_response(url=LIST_URL, json={"status": status, "message": "m"})
    async with DartScraper("k") as dart:
        with pytest.raises(DartAPIError, match=hint):
            await dart.search_disclosures(bgn_de="20261201", end_de="20261201")


def test_comma_joined_codes_are_explained():
    with pytest.raises(ValueError, match="-t 005930 000660"):
        check_ticker("005930,000660")
    assert check_ticker("가나,다라") == "가나,다라"  # 쉼표가 든 회사명은 그대로


@pytest.mark.parametrize("readme", ["README.md", "README.en.md"])
def test_readme_commands_survive_a_paste(readme):
    # 대화형 zsh 는 줄 끝 # 를 인자로 넘기고, cmd.exe 는 작은따옴표를 글자로 넘긴다.
    text = (ROOT / readme).read_text(encoding="utf-8")
    blocks = re.findall(r"^```bash\n(.*?)^```", text, re.M | re.S)
    assert blocks
    for line in "".join(blocks).splitlines():
        assert "#" not in line and "'" not in line, line
