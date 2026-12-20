"""공시 원문 마크업 → 텍스트(``dart._html_to_text``)가 내는 글을 고정한다.

원래는 ``BeautifulSoup(markup, "lxml")`` 로 트리를 만든 뒤 ``get_text`` 로 글을 뽑았다. 그 구현을
``_soup_text`` 로 여기 남겨 기준으로 삼는다 -- 트리를 만들지 않는 지금 구현이 한 글자도
다르면 안 된다 (``DisclosureDocument.text`` 는 MCP·CLI 출력이고 소비자가 저장하는 값이다).
"""

from __future__ import annotations

import random
import re
import subprocess
import sys
import warnings

import bs4
import pytest

from krx_news_client.scrapers.dart import _html_to_text


def _soup_text(markup: str) -> str:
    """0.7.0 까지의 ``_html_to_text`` 그대로(기준 구현)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", bs4.XMLParsedAsHTMLWarning)
        soup = bs4.BeautifulSoup(markup, "lxml")
    for tag in soup(["style", "script", "head"]):
        tag.decompose()
    text = soup.get_text("\n")
    lines = (re.sub(r"[ \t ]+", " ", line).strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line)


DART_DOCUMENT = (
    '<?xml version="1.0" encoding="utf-8"?><DOCUMENT><DOCUMENT-NAME>주요사항보고서</DOCUMENT-NAME>'
    "<BODY><COVER-TITLE>현금ㆍ현물배당결정</COVER-TITLE><P>1. 배당구분   : 결산배당</P>"
    '<TABLE><TR><TD>1주당 배당금(원)</TD><TD ALIGN="RIGHT">1,444</TD></TR>'
    "<TR><TD>배당금총액&nbsp;(원)</TD><TD>9,809,438,355,000</TD></TR></TABLE></BODY></DOCUMENT>"
)

#: (마크업, 나와야 하는 글). 규칙마다 하나씩.
KNOWN = [
    (
        DART_DOCUMENT,
        "주요사항보고서\n현금ㆍ현물배당결정\n1. 배당구분 : 결산배당\n1주당 배당금(원)\n1,444\n"
        "배당금총액 (원)\n9,809,438,355,000",
    ),
    ("<html><head><title>제목</title><meta charset='euc-kr'></head><body><p>본문</p></body></html>",
     "본문"),
    ("<p>앞</p><style>p { color: red }</style><script>var a = 1;</script><p>뒤</p>", "앞\n뒤"),
    # bs4 의 get_text 는 template·rt·rp 안의 글도 뺀다.
    ("<p>보임</p><template><p>안 보임</p></template><ruby>漢<rp>(</rp><rt>한</rt><rp>)</rp></ruby>",
     "보임\n漢"),
    ("앞<!-- 주석 -->뒤<?pi 지시?>끝", "앞\n뒤\n끝"),
    ("<p>한   줄\t안의&nbsp;&nbsp;공백</p>\n\n<p>  둘째 줄  </p><p> </p>",
     "한 줄 안의 공백\n둘째 줄"),
    ("<p>첫 줄<br>둘째 줄</p><pre>  들여쓴\n  두 줄  </pre>", "첫 줄\n둘째 줄\n들여쓴\n두 줄"),
    ("﻿<?xml version='1.0' encoding='utf-8'?><DOCUMENT><P>BOM 으로 시작</P></DOCUMENT>",
     "BOM 으로 시작"),
    ("<P>A &amp; B &lt; C</P><TD>&#49;&#x32;</TD>", "A & B < C\n12"),
    ("<TABLE><TR><TD>닫지 않은 칸<TR><TD>다음 줄</TABLE>꼬리", "닫지 않은 칸\n다음 줄\n꼬리"),
    ("", ""),
    ("태그 없는 글", "태그 없는 글"),
]


@pytest.mark.parametrize(("markup", "expected"), KNOWN)
def test_known_markup(markup, expected):
    assert _soup_text(markup) == expected  # 기대값은 예전 구현이 내던 글이다
    assert _html_to_text(markup) == expected


#: 깨진 마크업·경계 사례. 기대값을 적지 않고 기준 구현과 견준다(libxml2 가 고치는 방식을 따른다).
EDGE_CASES = [
    " ", "\n", "﻿", "﻿﻿x", "x﻿", "<", ">", "<p>", "</p>", "<!--", "<?", "&",
    "<![CDATA[안녕 <b>x</b>]]>", "\x00", "a\x00b", "<html>", "<head>x</head>y",
    "<head>a<body>b</head>c", "<head><p>inhead</p></head><p>out</p>", "<div><head>h</div>after",
    "<HEAD><TITLE>가</TITLE></HEAD><BODY>나</BODY>", "<body><title>t</title></body>",
    "<template>a<p>b</p></template>c", "<template><style>a</style>b</template>c<template>d",
    "<style>a<template>b</template>c</style>d", "<script>a</script><head>b</head>c",
    "<rt>a<p>b</rt>c", "<x:style>보임</x:style>", "<STYLE>a</STYLE>b<Script>c</Script>d",
    "<svg><style>x</style><text>t</text></svg>", "<noscript><p>a</p></noscript>",
    "<plaintext>a<b>c", "<xmp><b>a</b></xmp>", "<textarea> x </textarea>",
    "<frameset><frame>a</frameset>b", "<select><option>a<p>b</select>c",
    "<table><tr><td>a<table><tr><td>b</table>c</table>d", "<p>a</p></head>b",
    "a\x0bb\x0cc\x1cd\x85e f g　h", "a\r\nb\rc\n\nd", "&bogus; &#0; &#x3000; &nbsp",
    "<p a='>'>t</p>", '<p d="unterminated>t</p>', "<o:p>a</o:p><한글>b</한글>",
    "<p>" * 300 + "deep" + "</p>" * 300, "<div>" * 400 + "deep", "x" * 70_000 + "<p>y",
    "<!DOCTYPE html><!-- c --><p>a</p>", '<?xml version="1.0" encoding="euc-kr"?>\n<P>가</P>',
]


@pytest.mark.parametrize("markup", EDGE_CASES)
def test_edge_cases_match_the_soup_reference(markup):
    assert _html_to_text(markup) == _soup_text(markup)


_TAGS = [
    "DOCUMENT", "BODY", "SECTION-1", "TITLE", "P", "TABLE", "TR", "TD", "TU", "SPAN", "PGBRK",
    "IMG", "html", "head", "body", "title", "meta", "style", "script", "template", "p", "div",
    "span", "table", "tr", "td", "br", "pre", "textarea", "b", "ul", "li", "form", "select",
    "option", "o:p", "noscript", "svg", "frameset", "xmp", "rt", "rp", "ruby", "a", "h1", "article",
]
_PIECES = [
    "본문", "입니다", "1,234", "(주)삼성전자", "A&B", "x<y", "a>b", "&nbsp;", "&amp;", "&#160;",
    "&bogus;", " ", "  ", "\t", "\n", "\r\n", " ", "　", "\x0c", "\x85", " ", "﻿", "\x00",
    "<![CDATA[안녕]]>", "<!-- 주석 -->", "<!--", "<?pi data?>", "<!DOCTYPE html>", "</", "<", ">",
    "<>",
]
_ATTRS = ["", "", " ALIGN='RIGHT'", ' class="x y"', " a='>'", " b", ' d="unterminated']
_PREFIXES = [
    "", "", "<?xml version='1.0' encoding='utf-8'?>", "<!DOCTYPE html>", "﻿",
    "<html><head><meta charset='euc-kr'><title>제목</title></head><body>",
]


def _random_markup(rng: random.Random, depth: int = 0) -> str:
    """닫지 않거나 어긋난 태그가 섞인 마크업 조각."""
    out = []
    for _ in range(rng.randint(0, 6 if depth < 4 else 2)):
        if rng.random() < 0.5 or depth >= 6:
            out.append(rng.choice(_PIECES))
            continue
        tag = rng.choice(_TAGS)
        if rng.random() < 0.3:
            tag = tag.swapcase()
        opening, inner = f"<{tag}{rng.choice(_ATTRS)}", _random_markup(rng, depth + 1)
        shape = rng.random()
        if shape < 0.7:
            out.append(f"{opening}>{inner}</{tag}>")
        elif shape < 0.8:
            out.append(f"{opening}>{inner}")  # 닫지 않음
        elif shape < 0.9:
            out.append(f"{inner}</{tag}>")  # 짝 없는 닫는 태그
        else:
            out.append(f"{opening}>{inner}</{rng.choice(_TAGS)}>")  # 어긋난 짝
    return "".join(out)


def test_random_markup_matches_the_soup_reference():
    for seed in range(400):
        rng = random.Random(seed)
        markup = rng.choice(_PREFIXES) + _random_markup(rng)
        assert _html_to_text(markup) == _soup_text(markup), f"seed {seed}: {markup!r}"


def test_text_is_collected_without_building_a_soup(monkeypatch):
    # 트리를 만들면 1MB 에 1초 남짓 걸린다(사업보고서는 수 MB). 글만 모으면 그 15분의 1 이다.
    def no_soup(*args, **kwargs):
        raise AssertionError("document text must not build a BeautifulSoup tree")

    monkeypatch.setattr(bs4.BeautifulSoup, "__init__", no_soup)
    assert _html_to_text(DART_DOCUMENT) == KNOWN[0][1]


def test_importing_the_cli_does_not_load_bs4():
    # bs4 import 는 약 65ms 다. `krx-news` 를 띄울 때마다 내던 값이다.
    code = "import sys, krx_news_client.cli; raise SystemExit('bs4' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_no_module_imports_bs4():
    # beautifulsoup4 는 dev 의존성일 뿐이다.
    # 어느 모듈이든 다시 import 하면 설치 사용자에게서 깨진다.
    code = (
        "import importlib, pkgutil, sys, krx_news_client as p\n"
        "for m in pkgutil.walk_packages(p.__path__, p.__name__ + '.'):\n"
        "    importlib.import_module(m.name)\n"
        "raise SystemExit('bs4' in sys.modules)"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0
