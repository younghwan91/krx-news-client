"""모듈 경계를 오가는 dict 의 모양(TypedDict).

런타임에는 그냥 ``dict`` 다 -- 검증·변환을 더하지 않는다. 정규화된 결과는 pydantic 모델
(``NewsArticle``·``Disclosure`` 등, ``schemas.py``)이고, 여기 있는 것은 그 앞뒤의 날 JSON 이다.

- ``DartListItem``·``DartListResponse``: DART ``list.json`` 원본. ``search_disclosures*``
  가 돌려주는 값이 이 모양이다(공개 반환 타입은 하위호환을 위해 ``dict[str, Any]`` 그대로).
  필드는 DART 가 빠뜨리기도 해서 ``total=False``.
- ``DisclosureRow``: ``queries.disclosure_row`` 가 만드는 납작한 행. CLI ``--json``·``--csv``
  와 MCP ``recent_disclosures`` 도구가 같은 행을 쓴다.
"""

from __future__ import annotations

from typing import TypedDict


class DartListItem(TypedDict, total=False):
    """DART ``list.json`` 의 ``list`` 한 줄(모두 문자열)."""

    corp_code: str
    corp_name: str
    stock_code: str
    corp_cls: str
    report_nm: str
    rcept_no: str
    flr_nm: str
    rcept_dt: str
    rm: str


class DartListResponse(TypedDict, total=False):
    """DART ``list.json`` 응답 한 페이지. ``013``(데이터 없음)도 ``list=[]`` 로 채워 돌려준다."""

    status: str
    message: str
    page_no: int
    page_count: int
    total_count: int
    total_page: int
    list: list[DartListItem]


class DisclosureRow(TypedDict):
    """에이전트·JSON·CSV 출력용 공시 한 줄. 키 순서가 CSV 열 순서다."""

    rcept_no: str
    #: 접수일(KST) ``YYYY-MM-DD``.
    date: str
    company: str
    ticker: str
    title: str
    #: DART 법인구분(Y·K·N·E).
    market: str
    is_correction: bool
    url: str


#: ``DisclosureRow`` 의 키, 정의 순서대로(CLI ``--csv`` 열).
DISCLOSURE_ROW_FIELDS: tuple[str, ...] = tuple(DisclosureRow.__annotations__)
