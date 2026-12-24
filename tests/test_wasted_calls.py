"""헛호출·겹친 요청: 소진된 키, 회사 목록 동시 로드, 요청 간격, doctor 재시도."""

from __future__ import annotations

import asyncio
import io
import re
import time

import httpx
import pytest

from krx_news_client import DartQuotaExceededError, DartScraper, NaverNewsScraper
from krx_news_client.companies import load_companies
from krx_news_client.doctor import run_doctor
from tests.conftest import CORP_CODE_URL, corp_code_zip

LIST_URL = re.compile(r"https://opendart\.fss\.or\.kr/api/list\.json.*")


def _dart_keys(httpx_mock, exhausted: set[str]) -> list[str]:
    """``exhausted`` 에 든 키만 020 을 주는 DART. 쓴 키가 순서대로 쌓이는 목록을 돌려준다."""
    used: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        key = request.url.params["crtfc_key"]
        used.append(key)
        status = "020" if key in exhausted else "013"
        return httpx.Response(200, json={"status": status, "message": "m"})

    httpx_mock.add_callback(reply, url=LIST_URL, is_reusable=True)
    return used


async def _search(dart: DartScraper) -> None:
    await dart.search_disclosures(bgn_de="20261201", end_de="20261201")


async def test_exhausted_key_is_tried_once_then_last(httpx_mock):
    used = _dart_keys(httpx_mock, {"k1"})
    async with DartScraper(["k1", "k2", "k3"]) as dart:
        for _ in range(9):
            await _search(dart)
    assert used.count("k1") == 1
    assert {"k2", "k3"} <= set(used)


async def test_exhausted_keys_are_still_tried_and_recover(httpx_mock):
    exhausted = {"k1", "k2"}
    used = _dart_keys(httpx_mock, exhausted)
    async with DartScraper(["k1", "k2"]) as dart:
        with pytest.raises(DartQuotaExceededError):
            await _search(dart)
        exhausted.clear()  # 한도가 풀렸다
        used.clear()
        for _ in range(4):
            await _search(dart)
        assert len(used) == 4  # 풀린 뒤에는 요청마다 한 번이면 된다
        [working] = set(used)  # 표시가 남은 키는 이 키가 막힐 때까지 뒤에 있다
        exhausted.add(working)
        used.clear()
        await _search(dart)
    assert set(used) == {"k1", "k2"}


def test_overlapping_lookups_download_the_company_list_once(httpx_mock):
    httpx_mock.add_response(
        url=CORP_CODE_URL, content=corp_code_zip(), is_reusable=True
    )

    async def lookups() -> None:
        async with DartScraper("k") as dart:
            found = await asyncio.gather(*(load_companies(dart) for _ in range(5)))
        assert all(d is found[0] for d in found)

    asyncio.run(lookups())
    asyncio.run(lookups())  # 새 루프에서도 잠금이 깨지지 않는다
    assert len(httpx_mock.get_requests()) == 1


async def test_a_failed_company_download_does_not_block_the_next(httpx_mock):
    quota = b"<result><status>020</status><message>m</message></result>"
    httpx_mock.add_response(url=CORP_CODE_URL, content=quota)
    httpx_mock.add_response(url=CORP_CODE_URL, content=corp_code_zip())
    async with DartScraper("k") as dart:
        first, second = await asyncio.gather(
            load_companies(dart), load_companies(dart), return_exceptions=True
        )
    assert isinstance(first, DartQuotaExceededError)
    assert second.companies


async def test_overlapping_requests_keep_their_spacing(monkeypatch):
    slept: list[float] = []

    async def sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr("krx_news_client.scrapers.base.asyncio.sleep", sleep)
    naver = NaverNewsScraper("id", "secret")
    naver.min_delay = naver.max_delay = 10
    naver._last_request_time = time.monotonic()
    for _ in range(3):  # sleep 이 곧바로 끝나므로 겹친 요청과 같다
        await naver._throttle()
    assert [round(s, -1) for s in slept] == [10, 20, 30]


async def test_doctor_tries_each_source_once(httpx_mock):
    httpx_mock.add_exception(httpx.ConnectError("refused"), is_reusable=True)
    env = {"DART_API_KEY": "k", "NAVER_CLIENT_ID": "id", "NAVER_CLIENT_SECRET": "s"}
    await run_doctor(io.StringIO(), env=env)
    hosts = [r.url.host for r in httpx_mock.get_requests()]
    assert len(hosts) == len(set(hosts)) == 3
