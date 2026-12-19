# sample-health-api

korean-deck 평가용 최소 샘플 저장소입니다. 건강 데이터를 받는 수집 API(collection)가 이벤트를 발행하고, 소비 앱(ingest)이 받아 저장하는 구조를 Gradle 멀티 모듈로 나눴습니다. 빌드 래퍼와 저장 구현은 생략했습니다.

| 모듈 | 역할 |
| --- | --- |
| `core` | 공통 라이브러리 · 이벤트 발행 계약과 구현 |
| `collection` | `POST /v1/{collection}` 수집 API |
| `ingest` | 이벤트를 받아 저장하는 소비 앱 |
