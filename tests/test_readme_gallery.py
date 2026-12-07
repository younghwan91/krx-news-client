"""가이드(docs/guide*.md)의 예제 갤러리와 README 의 빠른 시작·DataFrame 조각을
목 응답으로 실제로 실행한다.

문서 예제가 API 이름·인자가 바뀐 뒤에도 그대로 남아 깨지는 것을 막는다. 조각은
Jupyter 처럼 최상위 ``await`` 를 쓰므로 ``PyCF_ALLOW_TOP_LEVEL_AWAIT`` 로 컴파일한다.
"""

from __future__ import annotations

import ast
import re
from datetime import date
from pathlib import Path

import pytest

from krx_news_client import DartScraper, Deduplicator, NaverNewsScraper, YonhapScraper

ROOT = Path(__file__).resolve().parent.parent
READMES = ["README.md", "README.en.md"]
GUIDES = ["docs/guide.md", "docs/guide.en.md"]
FENCE = re.compile(r"```python\n(.*?)```", re.S)


def _blocks(text: str) -> list[str]:
    return FENCE.findall(text)


def _gallery(name: str) -> list[str]:
    text = (ROOT / name).read_text(encoding="utf-8")
    start, end = text.index("<!-- gallery:start -->"), text.index("<!-- gallery:end -->")
    return _blocks(text[start:end])


def _quick_start(name: str) -> str:
    return _blocks((ROOT / name).read_text(encoding="utf-8"))[0]


GALLERY = [(name, i, code) for name in GUIDES for i, code in enumerate(_gallery(name))]


async def _run(code: str, namespace: dict) -> None:
    compiled = compile(code, "<readme>", "exec", flags=ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
    result = eval(compiled, namespace)  # noqa: S307 -- 문서 코드 조각 실행이 목적
    if result is not None:
        await result


def test_gallery_found():
    # 갤러리 표식이 사라지면 아래 테스트가 0건으로 조용히 통과한다.
    for name in GUIDES:
        assert len(_gallery(name)) >= 3, name


def test_gallery_matches_across_languages():
    # 한/영 가이드의 갤러리 코드가 갈라지지 않게 -- 주석만 다를 수 있다.
    def strip(code: str) -> list[str]:
        return [re.sub(r"\s+#.*$", "", line) for line in code.splitlines()]

    ko, en = _gallery("docs/guide.md"), _gallery("docs/guide.en.md")
    assert len(ko) == len(en)
    for a, b in zip(ko, en, strict=True):
        assert [re.sub(r'f?"[^"]*"', '""', x) for x in strip(a)] == [
            re.sub(r'f?"[^"]*"', '""', x) for x in strip(b)
        ]


@pytest.mark.parametrize(("name", "index", "code"), GALLERY, ids=lambda v: str(v)[:20])
async def test_gallery_snippet_runs(mocked_sources, capsys, name, index, code):
    async with (
        DartScraper.from_env() as dart,
        YonhapScraper() as yna,
        NaverNewsScraper.from_env() as naver,
    ):
        namespace = {
            "dart": dart, "yna": yna, "naver": naver, "date": date,
            "Deduplicator": Deduplicator,
        }
        await _run(code, namespace)
    if "print(" in code:
        assert capsys.readouterr().out.strip(), f"{name} snippet {index} printed nothing"
    if "prompt" in namespace:
        assert "배당 결정" in namespace["prompt"]


@pytest.mark.parametrize("name", READMES)
async def test_quick_start_runs(mocked_sources, capsys, name):
    await _run(_quick_start(name), {})
    out = capsys.readouterr().out
    assert "KS인더스트리" in out and "['101000']" in out


@pytest.mark.parametrize("name", READMES)
async def test_readme_dataframe_snippet_runs(mocked_sources, name):
    pytest.importorskip("pandas")
    [code] = [b for b in _blocks((ROOT / name).read_text(encoding="utf-8")) if "to_dataframe" in b]
    namespace: dict = {}
    await _run(code, namespace)
    assert list(namespace["df"]["ticker"]) == ["005930"]
    assert str(namespace["df"]["published_at"].dt.tz) == "Asia/Seoul"
