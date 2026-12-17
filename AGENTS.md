# 기여 작업 지침

- 먼저 [기여 가이드](CONTRIBUTING.md)와 수정할 플러그인의 설명서를 읽는다.
- 요청받은 플러그인만 변경한다. 스킬 개수나 조합을 강제하지 않고 사용자 설정이나 팀 기본값을 변경하지 않는다.
- 새 플러그인은 `plugins/`에 둔다. 동작이나 이름이 크게 바뀔 수 있는 정말 실험적인 것만 `labs/`와 `lab-` 이름을 쓰며, `labs/`에서 `plugins/`로 옮기는 것은 별도 요청과 리뷰를 거친다.
- 모든 스킬은 실험용을 포함해 Windows(PowerShell, WSL 불필요)와 macOS(zsh)를 지원한다. OS 전용 명령, 경로, 인코딩을 가정하지 않는다. 두 OS의 실행 방법을 문서화하고 실제 확인하지 않은 환경을 통과로 표시하지 않는다.
- [템플릿](templates/)을 복사한 뒤 예시 이름과 본문을 교체한다. 완성 예시는 [labs/example](labs/example/)을 참고한다. 배포 대상만 카탈로그에 등록한다.
- 스킬은 [스킬 작성 기준](CONTRIBUTING.md#스킬-작성-기준)을 따른다. 스킬 없이 실행한 기준 결과를 먼저 `evals/evals.json`에 남기고, `description`은 3인칭으로 무엇을 하는지와 언제 쓰는지를 함께 적는다. 본문은 500줄 이하로 두고 상세 자료는 `references/`로 나눈다.
- 공개할 수 없는 정보는 넣지 않는다. 실행 파일, 훅, 외부 서비스 연결은 필요한 이유와 권한을 한국어로 문서화한다.
- 카탈로그, 플러그인 메타데이터, 사용자 안내를 함께 갱신한다. `python scripts/validate.py`, `python -m unittest discover -s scripts`, `python scripts/run_plugin_tests.py`를 실행한다. 패키지 저장소 주소는 저장소 파일에 넣지 않고 PC의 pip 설정을 따른다.
