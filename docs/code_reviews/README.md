# 파일별 코드 리뷰·데이터 흐름 명세

`src/krx_news_client/` 의 소스 파일마다 1:1 로 대응하는 심층 리뷰 문서다. 경로는 원본 경로 뒤에 `.md` 를 붙인 것이다
(`src/krx_news_client/queries.py` → [`src/krx_news_client/queries.py.md`](src/krx_news_client/queries.py.md)).

- 기준 커밋: `ed3ccab`. 문서 안의 `path:line` 은 모두 이 커밋 기준이다. 이후 커밋에서는 줄 번호가 밀릴 수 있다.
  - 특히 `scrapers/dart.py` 는 #37 에서 import 1줄과 `_html_to_text` 4줄이 늘어, 89행 뒤는 +5 다.
- 문서마다 절 구성이 같다:
  1. 역할(누가 부르고 무엇을 부르나)
  2. 공개 인터페이스
  3. 데이터 흐름(원본 응답 → 모델 필드 매핑)
  4. 함수·클래스별 상세
  5. 오류·예외 모델
  6. 리뷰 소견(심각도·`path:line`·실패 시나리오·수정 제안·CONFIRMED/PLAUSIBLE)
  7. 테스트 커버리지
- 정적 분석만 했다(실행하지 않음). 전체를 묶은 우선순위와 수정 상태는 [AUDIT_MASTER.md](../../AUDIT_MASTER.md) 가 기준이다.
  - 여러 문서가 짚은 "한 번 부르는 DART·뉴스 조회가 오류를 빈 목록으로 돌려준다"(H1·H2)와 Windows `tzdata`(C1)는 #44 에서 고쳤다.

## 목록

| 원본 | 문서 | 요지 |
|---|---|---|
| `__init__.py` | [__init__.py.md](src/krx_news_client/__init__.py.md) | 공개 API 재노출 33개와 출처 모듈 |
| `easy.py` | [easy.py.md](src/krx_news_client/easy.py.md) | 동기 함수, 실행 중인 루프 안에서의 스레드 실행 |
| `queries.py` | [queries.py.md](src/krx_news_client/queries.py.md) | 공시 조회 규칙: 회사별/전 종목 경로, 기간 상한, 정렬·limit |
| `companies.py` | [companies.py.md](src/krx_news_client/companies.py.md) | 회사명 ↔ 종목코드, 24시간 메모리 캐시 |
| `cli.py` | [cli.py.md](src/krx_news_client/cli.py.md) | 하위 명령·옵션·종료 코드, watch 루프, CSV/JSON 출력 |
| `mcp_server.py` | [mcp_server.py.md](src/krx_news_client/mcp_server.py.md) | MCP 도구·프롬프트, 오류 전달 |
| `doctor.py` | [doctor.py.md](src/krx_news_client/doctor.py.md) | 키·네트워크·선택 설치 점검 |
| `frame.py` | [frame.py.md](src/krx_news_client/frame.py.md) | `to_dataframe` 열 순서·KST 유지 |
| `dedup.py` | [dedup.py.md](src/krx_news_client/dedup.py.md) | LRU 중복 제거 |
| `redact.py` | [redact.py.md](src/krx_news_client/redact.py.md) | DART 키 마스킹(문자열·예외·로그) |
| `models/__init__.py` | [models/__init__.py.md](src/krx_news_client/models/__init__.py.md) | 빈 패키지 표식 |
| `models/schemas.py` | [models/schemas.py.md](src/krx_news_client/models/schemas.py.md) | 모델 필드·KST·정정 판별 |
| `scrapers/__init__.py` | [scrapers/__init__.py.md](src/krx_news_client/scrapers/__init__.py.md) | 빈 패키지 표식 |
| `scrapers/base.py` | [scrapers/base.py.md](src/krx_news_client/scrapers/base.py.md) | httpx 클라이언트·throttle·재시도·키 마스킹 |
| `scrapers/dart.py` | [scrapers/dart.py.md](src/krx_news_client/scrapers/dart.py.md) | list.json·corpCode·document, 키 회전, 엄격/관용 |
| `scrapers/yonhap.py` | [scrapers/yonhap.py.md](src/krx_news_client/scrapers/yonhap.py.md) | RSS 파싱·종목코드 추출 |
| `scrapers/naver.py` | [scrapers/naver.py.md](src/krx_news_client/scrapers/naver.py.md) | 검색 API 페이지 넘기기·인자 검증 |
| `scrapers/toss.py` | [scrapers/toss.py.md](src/krx_news_client/scrapers/toss.py.md) | 비공식 API(차단 중)·페이지 한계 |
