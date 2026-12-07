"""krx-news-client 기본 사용 예제 -- await 없이 동기 함수로."""

from __future__ import annotations

import os

from krx_news_client import get_disclosures, get_news


def main() -> None:
    # 키 없이 연합뉴스 마켓+ RSS. 개인·비상업 용도만 허용된다(docs/guide.md "뉴스 소스와 이용 조건").
    for article in get_news(limit=5):
        print(f"[{article.category}] {article.title} ({article.published_at:%m-%d %H:%M})")

    # DART 공시는 무료 키가 있어야 한다: https://opendart.fss.or.kr/
    if os.environ.get("DART_API_KEY"):
        for filing in get_disclosures(keyword="자기주식", limit=5):
            print(f"{filing.company} {filing.title} {filing.url}")


if __name__ == "__main__":
    main()
