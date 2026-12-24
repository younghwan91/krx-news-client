"""결과 목록 → pandas ``DataFrame``. pandas 는 선택 설치다(``krx-news-client[pandas]``).

시각 열(``published_at``·``collected_at``)은 KST tz 를 그대로 가진다. naive 로 바꾸면
DB 의 ``timestamptz`` 에서 9시간 밀린다(``models.schemas._now_kst`` 주석).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from krx_news_client.models.schemas import KST

if TYPE_CHECKING:  # pragma: no cover
    import pandas

#: 사람이 먼저 보는 열. 있는 것만 이 순서로 앞에 두고 나머지는 모델 필드 순서.
LEAD_COLUMNS = ("published_at", "source", "company", "ticker", "tickers", "title", "url")
#: 빈 목록일 때도 이 열은 만든다(뉴스·공시 공통 필드).
EMPTY_COLUMNS = ("published_at", "source", "title", "url")


def _plain(value: Any) -> Any:
    """Enum 이면 그 값(``NewsSource.DART`` → ``"dart"``)으로, 아니면 그대로.

    Args:
        value: ``model_dump()`` 의 값 하나.

    Returns:
        DataFrame 칸에 넣을 값. datetime 은 tz 를 지닌 채 그대로 둔다.
    """
    return value.value if isinstance(value, Enum) else value


def to_dataframe(items: Iterable[BaseModel]) -> pandas.DataFrame:
    """``NewsArticle``·``Disclosure``·``Company`` 목록을 DataFrame 으로. 넣은 순서를 지킨다.

    뉴스와 공시를 섞어 넣으면 한쪽에만 있는 열은 비어(NaN) 나온다. ``source`` 같은 열은
    문자열(``"dart"``)로 바꾼다. 엑셀로 열 CSV 는 ``df.to_csv(path, encoding="utf-8-sig")``.

    Args:
        items: pydantic 모델들(``NewsArticle``·``Disclosure``·``Company`` 등).

    Returns:
        한 항목이 한 행인 DataFrame. ``LEAD_COLUMNS`` 중 있는 열을 앞에, 나머지는 모델 필드
        순서. 비었으면 ``EMPTY_COLUMNS`` 열만 있는 빈 DataFrame. 시각 열은 비었을 때도 KST tz 를
        지닌다.

    Raises:
        ImportError: pandas 가 설치되지 않았다(``krx-news-client[pandas]`` 안내).
    """
    try:
        import pandas as pd
    except ImportError as e:
        raise ImportError(
            "to_dataframe needs pandas: pip install 'krx-news-client[pandas]'"
        ) from e
    rows = [{k: _plain(v) for k, v in item.model_dump().items()} for item in items]
    if not rows:
        # 결과가 0건이어도 ``df["published_at"].dt`` 같은 코드가 그대로 돌게 열 타입을 맞춘다.
        times = pd.Series([datetime.now(tz=KST)]).iloc[:0]
        return pd.DataFrame({"published_at": times}, columns=list(EMPTY_COLUMNS))
    columns = list(dict.fromkeys(key for row in rows for key in row))
    lead = [c for c in LEAD_COLUMNS if c in columns]
    return pd.DataFrame(rows, columns=lead + [c for c in columns if c not in lead])
