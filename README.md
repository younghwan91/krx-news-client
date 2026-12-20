<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/brand/wordmark-dark.svg">
  <img alt="krx-news-client" src="docs/images/brand/wordmark-light.svg" width="272" height="52">
</picture>

# krx-news-client

**DART 공시와 한국 증시 뉴스(연합뉴스 RSS·네이버 검색 API)를 한 스키마로 받는 Python 클라이언트**

회사명으로 공시를 찾고 원문까지 읽으며, 키 없는 뉴스 피드와 종목 뉴스 검색도 씁니다. `await` 없는 파이썬 세 줄로도, 터미널에서 `uvx krx-news-client` 한 줄로도, AI 에이전트의 [MCP 서버](#ai-에이전트mcp)로도 쓸 수 있습니다.

[![CI](https://github.com/younghwan91/krx-news-client/actions/workflows/ci.yml/badge.svg)](https://github.com/younghwan91/krx-news-client/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/github/license/younghwan91/krx-news-client)](LICENSE)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-younghwan--chae-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/younghwan-chae/)

[문서](docs/guide.md) · [예제](examples/) · [English](README.en.md) · [이슈 제보](https://github.com/younghwan91/krx-news-client/issues)

</div>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/hero-dark.png">
  <img alt="다섯 회사를 회사명으로 조회한 90일치 DART 공시를 종류별 색으로 찍은 타임라인과, 그중 한 공시의 레코드와 원문 항목을 보여 주는 카드 두 장" src="docs/images/hero-light.png" width="100%">
</picture>

<p align="center"><sub>회사명으로 90일치 공시를 받고, 그중 한 건의 원문에서 배당금총액·기준일을 읽었습니다. 2026-12-06 실제 DART 실행 결과입니다(<code>scripts/make_hero.py</code>).</sub></p>

## 빠른 시작

```bash
pip install krx-news-client   # Python 3.11 이상
```

```python
from krx_news_client import get_news

for a in get_news(limit=3):   # 키 없음 (연합뉴스 마켓+ RSS)
    print(f"{a.published_at:%m-%d %H:%M}", a.tickers, a.title)
```

스크립트와 Jupyter 어디서나 그대로 실행됩니다. 연합뉴스 마켓+ 최신 기사가 최신순으로 나오고, `회사명[종목코드]` 표기가 있으면 `tickers`에 담깁니다(2026-11-26 실제 실행 결과).

```text
11-26 19:49 ['101000'] KS인더스트리, 50억원 유상증자…프라임라이트투자조합1호에 제3자배정
11-26 18:54 [] 자본시장개혁기구 수장에 메리츠 김용범…민간에 전권 부여(종합)
11-26 18:35 [] 무디스 "AI확산에 동일 산업 내 기업 간 신용도 격차 확대될 것"
```

DART 공시·원문 조회(`get_disclosures`·`read_disclosure`·`find_company`)는 무료 `DART_API_KEY`([opendart.fss.or.kr](https://opendart.fss.or.kr/)), 네이버 뉴스 검색(`search_news`)은 `NAVER_CLIENT_ID`·`NAVER_CLIENT_SECRET`([네이버 개발자 센터](https://developers.naver.com/apps/#/register))이 필요합니다. 회사명은 DART 정식 이름을 받으며 줄인 이름에는 후보 목록을 담은 `ValueError`를 냅니다.

```python
from krx_news_client import get_disclosures, to_dataframe

df = to_dataframe(get_disclosures(["삼성전자"], days=365))   # pip install 'krx-news-client[pandas]', KST 시간대 유지
```

폴링 루프나 백필에는 연결을 재사용하는 비동기 클래스(`DartScraper`·`YonhapScraper`·`NaverNewsScraper`)를 씁니다([예제 갤러리](docs/guide.md#예제-갤러리)).

## 터미널에서 바로

설치 없이 한 줄로 실행합니다. 키가 없어도 연합뉴스 마켓+ 최신 기사가 나옵니다.

<img alt="krx-news watch 와 krx-news dart 의 실제 터미널 출력: 관심 종목의 연합뉴스 기사와 DART 공시, 자기주식 공시 목록" src="docs/images/cli-demo.png" width="100%">

```bash
uvx krx-news-client                         # 연합뉴스 마켓+ 최신 기사 (키 없음)
uvx krx-news-client watch -t 005930 000660  # 관심 종목의 새 기사·공시가 뜰 때마다 한 줄씩
```

`pip install krx-news-client`(0.6.0 이상) 후에는 `krx-news`로 실행합니다. `krx-news dart -k 자기주식`(공시 필터), `krx-news doc 20261126000830`(원문), `krx-news search 삼성전자`(뉴스 검색), `krx-news doctor`(키·네트워크 점검) 외 `--since`·`--csv`·`--json` 옵션은 [가이드](docs/guide.md#터미널-cli)에 정리했습니다.

## AI 에이전트(MCP)

<!-- mcp-name: io.github.younghwan91/krx-news-client (MCP registry PyPI ownership check, see server.json) -->

Claude·Cursor 같은 에이전트가 DART 공시를 찾고 **원문 본문까지 읽게** 하는 읽기 전용 MCP 서버가 들어 있습니다.

```bash
claude mcp add krx-news -e DART_API_KEY=발급받은키 -- uvx --from 'krx-news-client[mcp]' krx-news-client-mcp
```

`recent_disclosures`·`read_disclosure` 도구와 `disclosure_briefing` 프롬프트를 제공하며, 약관상 AI 활용이 금지된 뉴스 소스는 넣지 않았습니다. Claude Desktop·Cursor·VS Code JSON 설정은 [가이드](docs/guide.md#ai-에이전트mcp-설정)를 참고하세요.

재무제표 쪽은 [fin-checkup](https://github.com/younghwan91/fin-checkup) 이 맡습니다 — DART 키 없이 재무비율 17개를 계산식과 함께 읽는 MCP 서버입니다.

## 무엇을 하나

| 소스 | 데이터 | 수집 방식 | 키 |
|---|---|---|---|
| DART (dart.fss.or.kr) | 공시 목록·원문 | 공식 Open API | 필요(무료) |
| 연합뉴스 (yna.co.kr) | 섹션별 최신 기사(마켓+·경제·산업·전체) | 공개 RSS | 없음 |
| 네이버 검색 API (openapi.naver.com) | 키워드·종목명 뉴스 검색 | 공식 Open API | 필요(무료) |
| 토스증권 (tossinvest.com) | 대시보드·종목별 뉴스, 기사 본문 | 비공식 내부 API | **2026-10-30 무렵부터 차단** |

- **여러 출처를 한 스키마로 묶습니다.** `Disclosure`와 `NewsArticle`이 `id`·`source`·`title`·`url`·`published_at`(KST, tz 포함)을 같은 이름으로 갖습니다.
- **조용한 0건 대신 예외를 올립니다.** 토스 차단은 `TossBlockedError`, 키 누락은 `NaverKeyMissingError`·`ValueError`, 잘못된 인자는 요청 전 `ValueError`, DART 한도 소진은 `DartQuotaExceededError`를 냅니다.
- **종목 뉴스를 검색하고 중복을 거릅니다.** `NaverNewsScraper.search_news()`는 최신순 최대 1,099건을 넘기고, `Deduplicator`는 처음 본 항목만 통과시킵니다.
- **DART 폴링과 백필 경로를 나눕니다.** `scrape_disclosures()`는 다중 키 자동 전환과 관용적 폴링을, `search_disclosures*()`·`fetch_document()`는 엄격한 백필을 맡습니다.

상세 사용법은 [가이드](docs/guide.md#상세-사용법)와 [`examples/`](examples/)에, OpenDART·네이버·pykrx·FinanceDataReader와의 비교는 [다른 방법과 비교](docs/comparison.md)에 있습니다.

## 주의사항

- **토스증권은 2026-10-30 무렵부터 차단되었습니다.** 브라우저 세션 쿠키 없는 요청을 `400 invalid-client-state`로 거절해 `TossBlockedError`가 납니다. 뉴스는 `YonhapScraper`·`NaverNewsScraper`를 쓰세요([토스 사용 시 주의](docs/guide.md#토스-사용-시-주의)).
- **연합뉴스 RSS는 비상업적 개인 용도 전용입니다.** 무단 전재·재배포와 AI 학습·활용이 금지되어 있습니다.
- **네이버 검색 API는 저장·캐싱·AI 입력·제3자 제공이 금지됩니다.** 출처·원본 링크 표시가 필요하며 장기 적재나 백테스트용으로는 맞지 않습니다.
- **저장·백테스트·LLM 입력에는 DART 공시를 쓰세요.** 전체 이용 조건과 환경 변수·기본값은 [뉴스 소스와 이용 조건](docs/guide.md#뉴스-소스와-이용-조건)과 [설정](docs/guide.md#설정)에서 확인하세요.

## 문서

| 문서 | 내용 |
|---|---|
| [가이드](docs/guide.md) | 동기 함수·DataFrame, 회사명 찾기, 터미널 CLI·MCP 설정, 예제 갤러리, 이용 조건·설정, 토스 주의, 응답 필드, 구조와 개발 |
| [구조](ARCHITECTURE.md) | 모듈 의존·호출 흐름, 외부 API·환경 변수·오류 모델 명세 |
| [다른 방법과 비교](docs/comparison.md) | OpenDART 직접 호출·네이버·pykrx·FinanceDataReader와 다룬 범위와 코드 비교 |
| [공시 제목 용어집](docs/glossary.md) | `keyword`·`-k`에 넣을 자주 나오는 DART 공시 제목 키워드와 영어 뜻, 정정·첨부 표시 |
| [예제](examples/) | 기본 사용법과 종목 알림 폴링 예제, 1년치 공시를 엑셀용 CSV로 저장하는 `filings_to_csv.py` |
| [변경 이력](CHANGELOG.md) | 버전별 변경 사항 |

## 같이 쓰면 좋은 것

| 레포 | 무엇을 하나 |
|---|---|
| [kiwoom-client](https://github.com/younghwan91/kiwoom-client) | 키움 REST API 파이썬 클라이언트. 시세·수급·호가·주문과 실시간 WebSocket, MCP 서버 |
| [krx-fundamentals-client](https://github.com/younghwan91/krx-fundamentals-client) | DART·KRX·네이버에서 기업 펀더멘털을 모아 Pydantic 모델로 돌려주는 라이브러리 |
| [fin-checkup](https://github.com/younghwan91/fin-checkup) | 상장사 재무제표를 지표 17개 신호등으로 읽어 주는 무료 도구. 계산식·경계값 공개, 투자권유 없음 |

## 기여 및 지원

- 기여 방법(개발 환경·테스트·커밋 규칙)은 [CONTRIBUTING.md](CONTRIBUTING.md), 처음이라면 [good first issue](https://github.com/younghwan91/krx-news-client/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22)부터 보세요.
- 버그 제보, 질문, 기능 제안은 [GitHub Issues](https://github.com/younghwan91/krx-news-client/issues)에 남겨 주세요.
- 만든 사람: **채영환 (Younghwan Chae)** · [GitHub @younghwan91](https://github.com/younghwan91) · [LinkedIn](https://www.linkedin.com/in/younghwan-chae/)

## 라이선스

Apache License 2.0 — 전문은 [LICENSE](LICENSE)를 참고하세요.
