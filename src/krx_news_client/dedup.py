"""폴링용 중복 제거.

토스 대시보드는 스냅샷이라 30초 간격으로 부르면 몇 분 동안 거의 전부 같은
기사가 다시 온다. DART ``scrape_disclosures`` 도 어제~오늘 구간을 매번 통째로
준다. 폴링 루프는 "처음 본 것만" 넘기면 되고, 그 판단을 여기서 한다
(daytrade-it 의 토스·DART 폴러에 거의 같은 코드가 두 벌 있던 것을 합쳤다).
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Hashable, Iterable
from typing import Generic, TypeVar

from krx_news_client.models.schemas import Disclosure, NewsArticle
from krx_news_client.settings import CACHE

T = TypeVar("T")


def default_key(item: NewsArticle | Disclosure) -> Hashable:
    """기사는 ``id``(source:url 해시), 공시는 접수번호가 있으면 접수번호.

    Args:
        item: 기사 또는 공시.

    Returns:
        중복 판단 키. 접수번호가 있는 공시는 ``"<source>:<rcept_no>"``, 그 밖에는 ``id``.
    """
    if isinstance(item, Disclosure) and item.rcept_no:
        return f"{item.source.value}:{item.rcept_no}"
    return item.id


class Deduplicator(Generic[T]):
    """본 적 없는 항목만 통과시킨다. 메모리는 최근 ``max_size`` 개(한 번에 온 묶음이 더 크면 그
    묶음 크기)로 제한한다.

    Example::

        dedup = Deduplicator()
        while True:
            for article in dedup.filter_new(await toss.scrape_news()):
                handle(article)
            await asyncio.sleep(180)

    다시 본 항목은 가장 최근으로 옮기므로(LRU), 계속 오는 항목은 밀려나지 않는다.
    """

    def __init__(
        self,
        key: Callable[[T], Hashable] = default_key,  # type: ignore[assignment]
        max_size: int = CACHE.dedup_max_size,
    ) -> None:
        """빈 기록으로 시작한다.

        Args:
            key: 항목 → 중복 판단 키. 기본 ``default_key``(기사 ``id``·공시 접수번호).
            max_size: 기억할 최대 키 수(1 이상). 넘으면 가장 오래 안 본 키부터 버린다.

        Raises:
            ValueError: ``max_size`` 가 1 미만.
        """
        if max_size < 1:
            raise ValueError(f"max_size 는 1 이상이어야 합니다: {max_size}")
        self._key = key
        self._max_size = max_size
        self._seen: OrderedDict[Hashable, None] = OrderedDict()

    def __len__(self) -> int:
        """기억하고 있는 키 수.

        Returns:
            ``max_size`` 와 마지막 묶음 크기 중 큰 값 이하의 정수.
        """
        return len(self._seen)

    def __contains__(self, item: T) -> bool:
        """본 적 있는 항목인가. 기록을 바꾸지 않는다.

        Args:
            item: 확인할 항목.

        Returns:
            ``key(item)`` 이 기록에 있으면 True.
        """
        return self._key(item) in self._seen

    def filter_new(self, items: Iterable[T]) -> list[T]:
        """``items`` 중 처음 보는 것만 순서대로 돌려주고 본 것으로 기록한다.

        같은 호출 안에서 키가 겹치면 첫 항목만 남는다. 다시 본 키는 최근으로 옮긴다.

        Args:
            items: 이번 폴링에서 받은 항목들.

        Returns:
            처음 보는 항목들(입력 순서).
        """
        fresh: list[T] = []
        batch: set[Hashable] = set()
        for item in items:
            k = self._key(item)
            batch.add(k)
            if k in self._seen:
                self._seen.move_to_end(k)
                continue
            self._seen[k] = None
            fresh.append(item)
        # 이번 묶음이 max_size 보다 크면 묶음 크기까지 기억한다. 그 안에서 버리면 같은 묶음이 다시
        # 올 때 버린 항목이 매번 새것으로 나온다.
        while len(self._seen) > max(self._max_size, len(batch)):
            self._seen.popitem(last=False)
        return fresh

    def mark_seen(self, items: Iterable[T]) -> None:
        """재시작 직후 이미 처리한 항목을 채워 넣을 때 쓴다.

        Args:
            items: 본 것으로 기록할 항목들(예: DB 에 이미 적재한 것).
        """
        self.filter_new(items)
