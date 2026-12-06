"""``docs/glossary(.en).md``: 공시 제목 키워드 표가 쓸 수 있는 키워드로 남아 있게 한다.

키워드는 2026-12-07 실제 DART 제목으로 확인했다(문서 첫 단락). 여기서는 네트워크 없이
문서끼리·코드와 어긋나지 않는지만 본다 -- 한·영 표가 같은 키워드를 같은 순서로 갖는지,
키워드가 자기 예시 제목에 실제로 들어 있는지(오타면 ``keyword`` 가 아무것도 못 찾는다),
정정 표시 목록이 ``CORRECTION_MARKERS`` 와 같은지.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from krx_news_client.models.schemas import CORRECTION_MARKERS

DOCS = Path(__file__).resolve().parent.parent / "docs"
GLOSSARIES = ["glossary.md", "glossary.en.md"]
#: | `키워드` | 영어 | 설명. 예: `실제 제목` |
ROW = re.compile(r"^\| `([^`]+)` \| ([^|]+) \| (.+)`([^`]+)` \|$", re.M)


def _rows(name: str) -> list[tuple[str, str, str]]:
    """(키워드, 영어, 예시 제목)."""
    text = (DOCS / name).read_text(encoding="utf-8")
    return [(kw, en.strip(), example) for kw, en, _, example in ROW.findall(text)]


@pytest.mark.parametrize("name", GLOSSARIES)
def test_glossary_has_at_least_twenty_keywords(name):
    keywords = [kw for kw, _, _ in _rows(name)]
    assert len(keywords) >= 20
    assert len(set(keywords)) == len(keywords)


def test_glossary_rows_match_across_languages():
    # 키워드·영어·예시 제목은 두 문서에서 같아야 한다 -- 설명만 언어가 다르다.
    assert _rows("glossary.md") == _rows("glossary.en.md")


@pytest.mark.parametrize("name", GLOSSARIES)
def test_glossary_keyword_matches_its_example_title(name):
    for keyword, _, example in _rows(name):
        # recent_disclosures 와 같은 규칙: 제목에 그대로 들어 있어야 찾는다
        assert keyword in example, (keyword, example)
        # DART 가운뎃점은 ㆍ(U+318D). ·(U+00B7)로 적으면 실제 제목에 맞지 않는다.
        assert "·" not in keyword + example, keyword


@pytest.mark.parametrize("name", GLOSSARIES)
def test_glossary_lists_every_correction_marker(name):
    text = (DOCS / name).read_text(encoding="utf-8")
    for marker in CORRECTION_MARKERS:
        assert f"`{marker}`" in text, marker
