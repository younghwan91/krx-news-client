"""회사명으로 1년치 DART 공시를 엑셀에서 바로 열리는 CSV 로 저장하는 예제.

    python examples/filings_to_csv.py 삼성전자              # → 삼성전자_공시.csv (최근 365일)
    python examples/filings_to_csv.py 현대자동차 --days 90

DART 무료 키(``DART_API_KEY``, https://opendart.fss.or.kr/)와 pandas 가 필요합니다
(``pip install 'krx-news-client[pandas]'``). 회사명은 DART 정식 이름입니다("현대차"가 아니라
"현대자동차"). 정정·첨부 공시는 뺍니다.
"""

from __future__ import annotations

import argparse
import os
import re
from collections import Counter
from collections.abc import Iterable, Sequence

from krx_news_client import get_disclosures, to_dataframe


def title_words(titles: Iterable[str]) -> Counter[str]:
    """공시 제목에 나온 말과, 그 말이 들어간 공시 건수.

    DART 제목은 띄어 쓰지 않으므로 괄호·대괄호·공백에서만 나눕니다
    (``주요사항보고서(자기주식취득결정)`` → ``주요사항보고서``, ``자기주식취득결정``).
    ``2026.09`` 처럼 글자가 없는 조각은 세지 않습니다.
    """
    counts: Counter[str] = Counter()
    for title in titles:
        words = re.split(r"[\s()\[\]]+", title)
        counts.update({w for w in words if re.search(r"[가-힣A-Za-z]", w)})  # 한 공시에 한 번
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="한 회사의 DART 공시를 엑셀용 CSV 로 저장합니다")
    parser.add_argument("company", help="DART 회사명이나 6자리 종목코드, 예: 삼성전자")
    parser.add_argument("--days", "-d", type=int, default=365,
                        help="최근 며칠 (기본 365, 최대 3660)")
    args = parser.parse_args(argv)

    if not os.environ.get("DART_API_KEY"):
        print("DART_API_KEY 가 없습니다. https://opendart.fss.or.kr/ 에서 무료로 발급받아 넣은 뒤\n"
              "`krx-news doctor` 로 설정을 확인하세요.")
        return 1

    try:
        filings = get_disclosures([args.company], days=args.days)
    except ValueError as e:  # 모르는 회사명(가까운 이름을 알려 줍니다)·기간 초과
        print(e)
        return 2

    path = f"{args.company}_공시.csv"
    # utf-8-sig: 파일 맨 앞에 BOM 이 있어야 엑셀이 한글을 깨뜨리지 않고 엽니다.
    to_dataframe(filings).to_csv(path, index=False, encoding="utf-8-sig")
    print(f"{args.company} 공시 {len(filings)}건을 {path} 에 저장했습니다.")

    top = title_words(d.title for d in filings).most_common(5)
    if top:
        print("제목에 자주 나온 말:")
        for word, count in top:
            print(f"  {count:>4}건  {word}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
