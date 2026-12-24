"""묶음 취소 뒤의 대기, 마지막 페이지의 이상한 항목, None 으로 넘긴 키."""

from __future__ import annotations

import asyncio
import re
import time

import httpx
import pytest

from krx_news_client import NaverNewsScraper
from krx_news_client.scrapers.naver import NaverKeyMissingError

NAVER_URL = re.compile(r"https://openapi\.naver\.com/v1/search/news\.json.*")


async def test_cancelled_requests_give_back_their_turn():
    naver = NaverNewsScraper("id", "secret")
    naver.min_delay = naver.max_delay = 100
    naver._last_request_time = time.monotonic()
    batch = asyncio.gather(*(naver._throttle() for _ in range(5)))
    await asyncio.sleep(0)  # 다섯이 모두 차례를 잡는다
    assert naver._last_request_time > time.monotonic() + 400
    batch.cancel()
    with pytest.raises(asyncio.CancelledError):
        await batch
    assert naver._last_request_time <= time.monotonic()


async def test_unreadable_last_page_keeps_the_earlier_articles(httpx_mock, monkeypatch):
    monkeypatch.setattr(NaverNewsScraper, "min_delay", 0)
    monkeypatch.setattr(NaverNewsScraper, "max_delay", 0)

    def reply(request: httpx.Request) -> httpx.Response:
        first = int(request.url.params["start"]) == 1
        items = [
            {
                "title": f"기사 {n}" if first else "",
                "link": f"https://example.com/{n}",
                "originallink": f"https://example.com/{n}",
                "description": "요약",
                "pubDate": "Wed, 23 Dec 2026 09:00:00 +0900",
            }
            for n in range(100 if first else 1)
        ]
        return httpx.Response(200, json={"total": 101, "items": items})

    httpx_mock.add_callback(reply, url=NAVER_URL, is_reusable=True)
    async with NaverNewsScraper("id", "secret") as naver:
        assert len(await naver.search_news("증시", limit=300)) == 100
    assert len(httpx_mock.get_requests()) == 2


def test_unset_keys_passed_as_none_explain_how_to_get_them():
    with pytest.raises(NaverKeyMissingError):
        NaverNewsScraper(None, None)  # type: ignore[arg-type]
