# lab-example

새 플러그인을 만들 때 참고하는 최소 예제입니다. 스킬 하나(`hello-world`)가 고정된 인사 한 줄로 답해, 플러그인이 설치되고 스킬이 호출되는지만 확인합니다. [템플릿](../../templates/)을 채우면 이 폴더와 같은 모양이 됩니다.

## 설치와 사용

`copilot plugin install lab-example@caldova`

- 지원 클라이언트: GitHub Copilot CLI, VS Code
- 포함된 스킬 또는 도구: `hello-world` 스킬
- 요청 예시: `Caldova hello-world 예제를 실행해 줘`
- 기대 결과: `안녕하세요! Caldova의 hello-world입니다.` 한 줄. 일반 인사에는 스킬이 동작하지 않습니다.

## Windows와 macOS에서 사용하기

플러그인을 지원하는 GitHub Copilot CLI나 VS Code가 설치되어 있다고 가정합니다.

| 환경 | 추가 필수 도구 | 설치 및 실행 방법 |
| --- | --- | --- |
| Windows (PowerShell, WSL 없이) | 없음 | 위 설치 명령과 같음 |
| macOS (zsh) | 없음 | 위 설치 명령과 같음 |

## 권한과 영향

없음. 명령을 실행하거나 파일을 바꾸지 않고, 외부에 연결하지 않습니다.

## 구성

| 파일 | 역할 |
| --- | --- |
| [plugin.json](plugin.json) | 설치 이름(`name`), 버전, 설명. 카탈로그 항목과 `name`·`version`이 같아야 합니다. |
| [README.md](README.md) | 이 안내. 템플릿의 절을 그대로 채웁니다. |
| [skills/hello-world/SKILL.md](skills/hello-world/SKILL.md) | 스킬 지침. `description`에 무엇을 하는지와 언제 쓰는지(언제 쓰지 않는지)를 함께 적습니다. |
| [skills/hello-world/evals/evals.json](skills/hello-world/evals/evals.json) | 스킬이 동작해야 하는 요청과 동작하지 않아야 하는 요청, 기대 결과. |

카탈로그 등록은 [marketplace.json](../../.github/plugin/marketplace.json)의 `lab-example` 항목을 참고하세요.
