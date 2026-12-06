"""README 히어로 이미지: 회사명으로 부른 DART 공시 타임라인과 그 공시의 원문.

지금 누구나 받을 수 있는 데이터만 그린다. 토스 뉴스는 2026-10-30 무렵부터 막혔고, 연합뉴스
RSS(재배포·AI 이용 금지)와 네이버 검색(제3자 제공 금지)은 공개 README 그림에 쓸 수 없다.
DART 는 금융감독원 공식 Open API 라 이 제약이 없다.

실행 (레포 루트, 공통 접두 ``uv run --with matplotlib --with numpy python``):
    scripts/make_hero.py              # 실수집 → docs/images/hero-data.json → PNG 두 장
    scripts/make_hero.py --from-json  # 저장된 JSON 으로 다시 그리기 (네트워크 없음)

DART 키는 환경변수(``DART_API_KEY``, ``_2``, ``_3``)로만 읽는다 — 값을 출력하지 않는다.
회사별 검색이라 종목당 한두 번 + 원문 한 번, 모두 열 번 안쪽으로 끝난다.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
from hero_style import SERIES, caption, render_both  # noqa: E402

KST = ZoneInfo("Asia/Seoul")
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "docs" / "images" / "hero-data.json"
#: 고정폭 글꼴에 한글이 없어 네모로 나온다 -- 글자별로 한글 글꼴에 넘긴다.
MONO = ["DejaVu Sans Mono", "Noto Sans KR"]

#: 그림에 보일 회사 (위→아래). 조회는 DART 회사명으로, 그림 안 라벨은 영어로.
#: 초대형주(삼성전자 등)는 지분 공시가 하루 수십 건이라 점이 뭉개져 넣지 않는다.
COMPANIES = [
    ("NAVER", "NAVER"),
    ("셀트리온", "Celltrion"),
    ("LG화학", "LG Chem"),
    ("KB금융", "KB Financial"),
    ("삼성물산", "Samsung C&T"),
]
WINDOW_DAYS = 90

#: 공시 종류 (범례 순서 = 색 순서 blue → amber → green → violet). 제목 키워드로 나눈다.
KINDS = [
    ("Material event", ("주요사항보고서", "결정", "체결", "자기주식", "주요경영사항")),
    ("Earnings & reports", ("사업보고서", "분기보고서", "반기보고서", "실적", "기업설명회")),
    ("Ownership", ("대량보유", "소유상황", "주요주주", "소유주식변동")),
    ("Other", ()),
]
NUMBERED = re.compile(r"^\d+(-\d+)?\.\s+[^\d\s]")


def kind_of(title: str) -> str:
    for name, words in KINDS:
        if any(w in title for w in words):
            return name
    return KINDS[-1][0]


def body_pairs(text: str) -> list[list[str]]:
    """원문 텍스트에서 ("2. 사채의 권면총액 (원)", "335,000,000,000") 같은 쌍을 뽑는다."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("## ")]
    pairs = []
    for head, value in zip(lines, lines[1:], strict=False):
        if (NUMBERED.match(head) and not NUMBERED.match(value) and any(c.isdigit() for c in value)
                and value != "-" and len(value) <= 40):
            if [head, value] not in pairs:
                pairs.append([head, value])
    return pairs


# ---------------------------------------------------------------- collect
def collect() -> dict:
    from krx_news_client import find_company, get_disclosures, read_disclosure

    companies = [find_company(name) for name, _ in COMPANIES]
    rows = get_disclosures([c.stock_code for c in companies], days=WINDOW_DAYS)
    items = [
        {
            "ticker": d.ticker, "company": d.company, "title": " ".join(d.title.split()),
            "published_at": d.published_at.isoformat(), "rcept_no": d.rcept_no,
            "kind": kind_of(d.title),
        }
        for d in rows
    ]
    # 카드에 원문을 보일 공시: "번호. 항목" 바로 다음 줄이 숫자 값인 쌍이 셋 이상 나오는
    # 가장 최근의 주요사항 공시(표지·빈 칸만 있는 공시는 그림으로 읽히지 않는다).
    material = sorted((it for it in items if it["kind"] == "Material event"),
                      key=lambda it: ("결정" in it["title"], it["rcept_no"]), reverse=True)
    best: tuple[dict, list] | None = None
    for candidate in material[:5]:
        pairs = body_pairs(read_disclosure(candidate["rcept_no"], max_chars=20000))
        if best is None or len(pairs) > len(best[1]):
            best = (candidate, pairs)
        if len(pairs) >= 3:
            break
    featured, pairs = best
    end = datetime.now(tz=KST).date()
    return {
        "collected_at": datetime.now(tz=KST).isoformat(),
        "window": {"start": (end - timedelta(days=WINDOW_DAYS)).isoformat(),
                   "end": end.isoformat()},
        "companies": [
            {"query": q, "label": label, "code": c.stock_code}
            for (q, label), c in zip(COMPANIES, companies, strict=True)
        ],
        "featured": {**featured, "pairs": pairs[:6]},
        "items": items,
    }


# ---------------------------------------------------------------- draw
def _days(ts: str, start: date) -> float:
    return (datetime.fromisoformat(ts).astimezone(KST).date() - start).days


def _fmt(ts: str) -> str:
    return datetime.fromisoformat(ts).astimezone(KST).strftime("%Y-%m-%d (KST)")


def _ellipsis(s: str, n: int) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _card(fig, p, x0, y0, w, h, color, head, fields, value_dx=0.115):
    """레코드 카드 한 장 (figure 좌표). head 는 출처 라벨, fields 는 (이름, 값) 목록."""
    from matplotlib.patches import FancyBboxPatch

    box = FancyBboxPatch((x0, y0), w, h, boxstyle="round,pad=0,rounding_size=0.008",
                         transform=fig.transFigure, fc=p["surface2"], ec=p["grid"], lw=1,
                         zorder=1)
    fig.add_artist(box)
    # 출처 색 띠 (왼쪽 세로)
    fig.add_artist(FancyBboxPatch((x0, y0), 0.006, h, boxstyle="square,pad=0",
                                  transform=fig.transFigure, fc=color, ec="none", zorder=2))
    fig.text(x0 + 0.018, y0 + h - 0.035, head, color=p["ink"], fontsize=11, weight="bold",
             ha="left", va="top", transform=fig.transFigure)
    row_h = (h - 0.08) / len(fields)
    for i, (k, v) in enumerate(fields):
        y = y0 + h - 0.085 - i * row_h
        fig.text(x0 + 0.018, y, k, color=p["ink3"], fontsize=9.5, family=MONO,
                 ha="left", va="top", transform=fig.transFigure)
        fig.text(x0 + value_dx, y, v, color=p["ink2"], fontsize=9.5,
                 ha="left", va="top", transform=fig.transFigure)


def draw_factory(data: dict):
    start = date.fromisoformat(data["window"]["start"])
    end = date.fromisoformat(data["window"]["end"])
    companies = data["companies"]
    rows = {c["code"]: i for i, c in enumerate(companies)}
    items = [it for it in data["items"] if it["ticker"] in rows]
    n_days = (end - start).days + 1
    featured = data["featured"]

    def draw(fig, _ax, p):
        _ax.remove()
        ax = fig.add_axes([0.14, 0.47, 0.84, 0.36])
        colors = {name: p[SERIES[i]] for i, (name, _) in enumerate(KINDS)}

        # 접수일만 있어 같은 날 공시는 한 x 에 모인다. 행 안에서 세로로 벌려 겹침을 줄인다
        # (행 안의 세로 위치는 뜻이 없다).
        lanes = 7
        offs = [-0.36 + 0.72 * k / (lanes - 1) for k in range(lanes)]
        centre = sorted(range(lanes), key=lambda k: abs(offs[k]))
        used: dict[tuple[int, int], int] = {}
        for name, _ in KINDS:
            seq = [it for it in items if it["kind"] == name]
            if not seq:
                continue
            xs, ys = [], []
            for it in sorted(seq, key=lambda it: it["rcept_no"]):
                x, r = _days(it["published_at"], start), rows[it["ticker"]]
                n = used.get((x, r), 0)
                used[(x, r)] = n + 1
                xs.append(x)
                ys.append(r + offs[centre[n % lanes]])
            ax.scatter(xs, ys, s=46, color=colors[name], edgecolors=p["surface"],
                       linewidths=1.0, alpha=0.95, zorder=3, label=f"{name} ({len(seq)})")

        months = [d for d in range(n_days) if (start + timedelta(days=d)).day == 1]
        ax.set_xticks(months)
        ax.set_xticklabels([(start + timedelta(days=d)).strftime("%b %Y") for d in months],
                           ha="left")
        ax.set_xlim(-1, n_days)
        ax.grid(True, axis="x")
        ax.grid(False, axis="y")
        ax.set_yticks(range(len(companies)))
        ax.set_yticklabels([f"{c['label']}  {c['code']}" for c in companies])
        ax.set_ylim(len(companies) - 0.5, -0.5)
        for y in range(len(companies)):
            ax.axhline(y, color=p["grid"], lw=1, zorder=0)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.0), ncol=len(KINDS),
                  handletextpad=0.3, columnspacing=1.4, borderaxespad=0.0)
        fig.suptitle("Ask by company name, get every DART filing, then read the filing itself",
                     x=0.01, y=1.0, ha="left", fontsize=16, weight="bold", color=p["ink"])
        names = ", ".join(f'"{c["query"]}"' for c in companies[:2])
        fig.text(0.01, 0.925, f"get_disclosures([{names}, ...], days={WINDOW_DAYS})",
                 family=MONO, fontsize=11, color=p["ink2"], ha="left", va="top",
                 transform=fig.transFigure)

        cw, ch, cy = 0.41, 0.31, 0.02
        _card(fig, p, 0.14, cy, cw, ch, p["blue"], "Disclosure  (one row of the result)", [
            ("published_at", _fmt(featured["published_at"])),
            ("company", f'{featured["company"]}  ({featured["ticker"]})'),
            ("title", _ellipsis(featured["title"], 30)),
            ("rcept_no", featured["rcept_no"]),
        ])
        _card(fig, p, 0.57, cy, cw, ch, p["ink3"],
              f'read_disclosure("{featured["rcept_no"]}")  -> filing text',
              [(_ellipsis(k, 20), _ellipsis(v, 22)) for k, v in featured["pairs"][:4]],
              value_dx=0.235)
        caption(fig, (
            f"Live pull with krx-news-client on {data['collected_at'][:10]}, "
            f"{start:%Y-%m-%d} to {end:%Y-%m-%d}, correction filings left out. "
            "DART Open API filings carry the receipt date only.\n"
            "Kinds are grouped by title keywords for the picture; the library returns the "
            "title as filed."
        ), p)

    return draw


# ---------------------------------------------------------------- main
def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    # httpx 가 찍는 요청 URL 에 DART 키가 실린다 — 출력하지 않는다.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-json", action="store_true", help="수집 없이 hero-data.json 으로 그린다")
    args = ap.parse_args()

    if args.from_json:
        data = json.loads(DATA.read_text(encoding="utf-8"))
    else:
        data = collect()
        DATA.parent.mkdir(parents=True, exist_ok=True)
        DATA.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        logging.info("saved %s (%d items)", DATA, len(data["items"]))

    paths = render_both(draw_factory(data), out_dir=str(ROOT / "docs" / "images"), name="hero",
                        figsize=(12, 5.4))
    for pth in paths:
        print(pth)


if __name__ == "__main__":
    main()
