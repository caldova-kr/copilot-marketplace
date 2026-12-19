# AGENTS.md

- 앱 모듈(collection, ingest)은 서로 참조하지 않고 core만 의존한다.
- 수집 API는 POST에 200 `{ "ok": true }`를 반환한다. 상태 코드와 응답 형식을 바꾸지 않는다.
- 이벤트 발행은 `EventPublisher` 계약으로만 호출하고, 구현은 `app.events.mode` 설정으로 고른다.
- 검증: `./gradlew :<module>:test`. 실행하지 못한 검사는 통과로 보고하지 않는다.
- 요청 전에는 commit과 push를 하지 않는다.
