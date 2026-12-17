# 플러그인 기여 가이드

공개 저장소입니다. 내부 문서, 고객 정보, 비공개 URL, 인증 정보는 예제나 테스트 데이터에도 넣지 마세요.

## 배포 기준: Windows와 macOS 모두 지원

모든 스킬은 실험용을 포함해 **Windows 기본 환경(WSL 없이 PowerShell)과 macOS 터미널(zsh)**에서 같은 요청에 같은 핵심 결과를 제공해야 합니다. 두 환경 중 하나에서만 동작하면 배포하지 않습니다.

- 지침만으로 충분하다면 셸이나 파일 접근을 요구하지 마세요. 지침에 나오는 명령도 호환성 확인 대상입니다.
- 스크립트는 가급적 Python이나 Node.js로 한 번 작성하고, 필요한 버전과 두 환경의 실행 명령을 명시하세요. 셸 전용 기능이 필요하면 PowerShell과 zsh 양쪽 절차를 제공합니다.
- 경로를 문자열로 이어 붙이지 말고 `pathlib` 또는 `node:path`를 사용하세요. 공백·한글이 있는 경로는 인용하고, 드라이브 문자나 홈 경로를 고정하지 마세요. 파일은 UTF-8로 읽고 CRLF와 LF를 모두 처리하세요.
- `bash`, `sed`, `chmod`, `open`, `pbcopy` 등이 모든 환경에 있다고 가정하지 마세요. 추가 도구가 필요하면 OS별 설치 방법과 도구가 없을 때의 안내를 제공합니다.

## 스킬 작성 기준

[Agent Skills 사양](https://agentskills.io/specification)과 [Anthropic 스킬 작성 모범 사례](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)를 따릅니다. 작성 흐름은 Anthropic의 [skill-creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator)를 참고하세요. GitHub Copilot, Claude Code, Codex 등 같은 사양을 지원하는 에이전트에서 그대로 사용할 수 있습니다.

### 평가부터 시작

1. 사용자가 실제로 할 요청 2~3개를 정합니다.
2. **스킬 없이** 에이전트에게 요청하고 결과를 기록합니다. 반복되는 실패, 빠진 맥락, 사용자가 매번 다시 지시하는 내용이 스킬에 넣을 내용입니다.
3. 요청과 기대 결과를 스킬 폴더의 `evals/evals.json`에 저장합니다. `labs/`의 실험용은 생략할 수 있지만, 그때도 요청과 기대 결과를 PR 설명에 적어 5단계 비교에 씁니다.
4. 실패를 해결하는 데 필요한 지침만 작성합니다.
5. 같은 요청을 스킬을 적용해 다시 실행하고 기준 결과와 비교합니다. 결과가 좋아질 때까지 지침을 고칩니다.

```json
{
  "skill_name": "writing-release-notes",
  "evals": [
    {"id": 1, "prompt": "지난주 병합된 PR로 릴리스 노트 써 줘", "expected_output": "변경 유형별로 묶은 릴리스 노트", "files": []}
  ]
}
```

`plugins/`의 스킬은 `evals.json`이 필수이고, `labs/`의 실험용만 선택 사항입니다.

### 메타데이터

| 필드 | 규칙 |
| --- | --- |
| `name` | 1~64자, 영문 소문자·숫자·하이픈(하이픈으로 시작·끝나거나 연속 사용 불가), 폴더명과 동일, `anthropic`·`claude` 사용 불가. 동명사형 권장(`writing-release-notes`, `reviewing-terraform`) |
| `description` | 1024자 이하, XML 태그 금지, **3인칭으로 무엇을 하는지 + 언제 쓰는지**. 사용자가 실제로 쓸 한국어 표현도 넣습니다. |
| `compatibility` | 필요한 런타임·도구가 있을 때만 작성합니다(예: `Requires Python 3.9+`). 500자 이하. |
| `license`, `metadata` | 선택 사항입니다. `metadata`는 문자열 키와 문자열 값만 씁니다. |

에이전트는 시작할 때 `name`과 `description`만 보고 스킬을 고릅니다. 설명이 모호하면 스킬이 호출되지 않으므로, 해당 작업과 키워드를 구체적으로 적습니다.

```yaml
description: Drafts release notes from merged pull requests grouped by change type. Use when the user asks for release notes, a changelog, 릴리스 노트, or 변경 사항 정리, even if they do not mention pull requests.
```

### 본문과 파일 구성

- **짧게 씁니다.** 에이전트가 이미 아는 일반 지식은 빼고, 이 작업에서만 필요한 판단 기준과 그 이유를 적습니다. `MUST`를 반복하기보다 왜 중요한지 설명합니다.
- **자유도를 작업 위험에 맞춥니다.** 여러 방법이 가능하면 원칙만 제시하고, 순서가 틀리면 안 되는 작업은 정확한 명령이나 스크립트를 제공합니다.
- **작업 순서와 검증 루프를 둡니다.** 여러 단계 작업에는 복사해 쓸 체크리스트를 제공하고, `검증 → 수정 → 재검증` 순서를 명시합니다.
- **예시를 넣습니다.** 결과 형식이 중요하면 입력과 출력 예시를 보여 줍니다.
- **용어를 통일하고 시점 표현을 피합니다.** "2026년 이후에는"처럼 곧 틀릴 내용은 쓰지 않습니다.
- **필요할 때만 불러오게 나눕니다.** `SKILL.md` 본문은 500줄 이하로 유지합니다. 상세 자료는 `references/`, 실행 코드는 `scripts/`, 결과물 템플릿은 `assets/`에 두고 `SKILL.md`에서 한 단계로만 링크하며 언제 읽을지 적습니다. 300줄이 넘는 참고 문서에는 목차를 둡니다.
- **스크립트가 문제를 직접 처리합니다.** 실패 원인과 해결 방법을 오류 메시지로 알려 주고, `python scripts/tool.py`처럼 인터프리터와 함께 실행하도록 안내합니다.
- **설명과 동작을 일치시킵니다.** 설명에 없는 파일 변경, 외부 전송, 권한 상승을 하지 않습니다.

## 1. 설치 단위 정하기

기존 플러그인에 스킬을 추가하거나, 별도로 설치할 수 있는 플러그인을 만드세요. 어떤 기능을 함께 제공할지는 제작자가 정합니다. 스킬 수에는 제한이 없습니다. 에이전트, MCP 서버, 훅을 추가한다면 [지원 형식](https://docs.github.com/en/copilot/reference/plugin-and-marketplace-reference)을 확인하고 대상 클라이언트와 권한을 명시하세요.

| 구분 | 폴더 | 플러그인 이름 예시 |
| --- | --- | --- |
| 기본 | `plugins/my-plugin/` | `my-plugin` |
| 실험 | `labs/my-plugin/` | `lab-my-plugin` |

새 플러그인은 `plugins/`에 둡니다. 다음처럼 정말 실험적인 것만 `labs/`에 `lab-` 이름으로 올립니다.

- 동작 방식이나 이름이 크게 바뀔 수 있어 사용자가 기대면 안 되는 아이디어
- 미리 보기 기능이나 바뀔 수 있는 외부 API에 기대는 것
- 소수에게 먼저 받아 보고 계속 둘지 정할 시도

폴더명과 이름에는 영문 소문자, 숫자와 단어 사이의 하이픈만 사용합니다. `lab-`은 `labs/`의 이름에만 붙입니다.

## 2. 템플릿 복사하기

템플릿을 채운 완성 예시는 [labs/example](labs/example/)입니다. 폴더 구성, `plugin.json`, README의 절, 스킬 `description`, `evals.json`, 카탈로그 항목을 이 예제와 비교하며 작성하세요.

저장소 루트에서 새 브랜치를 만들고 다음 예시의 `my-plugin`, `my-skill`을 원하는 이름으로 바꿔 실행하세요. 기존 경로를 덮어쓰지 않도록 먼저 확인합니다. 실험용이면 `plugins` 대신 `labs`를 씁니다.

**Windows (PowerShell)**

```powershell
Copy-Item -Recurse templates/plugin plugins/my-plugin
New-Item -ItemType Directory -Path plugins/my-plugin/skills
Copy-Item -Recurse templates/skill plugins/my-plugin/skills/my-skill
```

**macOS (zsh)**

```sh
cp -R templates/plugin plugins/my-plugin
mkdir -p plugins/my-plugin/skills
cp -R templates/skill plugins/my-plugin/skills/my-skill
```

- [plugin.json](templates/plugin/plugin.json): `name`, `version`, `description`을 작성합니다. 설치 명령에 쓰이는 `name`은 카탈로그 전체에서 고유해야 합니다.
- [README.md](templates/plugin/README.md): 사용 예, 예상 결과, 외부 연결 및 권한을 설명합니다.
- [SKILL.md](templates/skill/SKILL.md): [스킬 작성 기준](#스킬-작성-기준)에 따라 `name`, `description`, 본문을 작성합니다. 스킬 없이 다른 구성 요소만 제공하면 `skills` 폴더는 필요 없습니다.
- [evals.json](templates/skill/evals/evals.json): 스킬 없이 실행해 본 요청과 기대 결과를 적습니다.

기존 플러그인에 스킬만 추가할 때는 스킬 템플릿만 복사하고 플러그인 설명서와 버전을 갱신하세요.

## 3. 카탈로그에 등록하기

[marketplace.json](.github/plugin/marketplace.json)의 `plugins` 배열에 아래 형식으로 추가합니다. `source`는 **저장소 루트 기준**입니다. 기존 플러그인을 변경했다면 새 항목 대신 기존 항목을 수정하세요.

```json
{
  "name": "my-plugin",
  "source": "./plugins/my-plugin",
  "version": "0.1.0",
  "description": "플러그인으로 할 수 있는 일을 한 문장으로 설명합니다."
}
```

실험용은 `name`에 `lab-`, `source`에 `./labs/`, `description` 앞에 `[실험]`을 붙입니다. `name`과 `version`은 플러그인의 `plugin.json`과 일치해야 합니다. [플러그인 목록](README.md#플러그인-고르기)에도 링크를 추가하세요.

## 4. 검증하고 PR 열기

Python 3.9 이상에서 다음 명령으로 카탈로그, 필수 파일, 이름 중복, 경로, 스킬 헤더를 확인합니다.

**Windows (PowerShell, Python Launcher 사용)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/validate.py
.\.venv\Scripts\python.exe -m unittest discover -s scripts
.\.venv\Scripts\python.exe scripts/run_plugin_tests.py
```

**macOS (zsh)**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/validate.py
python -m unittest discover -s scripts
python scripts/run_plugin_tests.py
```

플러그인 테스트는 결과물이 열리지 않거나 깨지는 상황과 실행 중 오류(처리되지 않은 예외, 잘못된 입력에서의 충돌)만 막습니다. 문체 규칙, 경고 문구, 세부 동작은 테스트로 고정하지 않고 리뷰와 실제 사용으로 확인합니다. 테스트가 두꺼워지면 유지 비용이 기능보다 커지기 때문입니다.

`run_plugin_tests.py`는 `tests/` 폴더가 있는 플러그인마다 임시 가상 환경을 따로 만들어 그 플러그인의 `requirements.txt`를 설치하고 테스트를 실행합니다. 다른 플러그인이 설치한 패키지에 기대어 통과하지 않도록 하기 위해서입니다. pip는 PC의 전역 설정을 따르므로 사내 패키지 프록시를 쓰는 PC에서는 그대로 프록시를 거칩니다. 패키지 저장소 주소를 저장소 파일에 넣지 마세요.

Office 파일을 만드는 플러그인은 `tests/samples.py`에 샘플 생성 코드를 두세요. `run_plugin_tests.py --samples out/samples`가 플러그인별로 샘플을 만듭니다. Windows에서는 `.\.venv\Scripts\python.exe scripts/run_plugin_tests.py --samples out/samples`, macOS에서는 `.venv/bin/python scripts/run_plugin_tests.py --samples out/samples`로 실행합니다. CI가 LibreOffice로 렌더링하고 [ooxml-validate](tools/ooxml-validate/)로 PowerPoint 복구 오류를 검사합니다.

GitHub Actions는 Windows와 macOS에서 위 구조 검사와 단위 테스트를 실행합니다. **CI 통과만으로 실제 스킬 동작이 검증되지는 않습니다.** 코드를 검토한 뒤 두 OS에서 각각 `copilot --plugin-dir ./plugins/my-plugin`(실험용은 `./labs/my-plugin`)으로 새 세션을 열고 다음을 확인하세요.

- [ ] 같은 예시 요청으로 스킬이 호출되고 문서에 적힌 결과가 나옵니다.
- [ ] 평가 요청(`evals.json` 또는 PR 설명)을 스킬 없이 실행한 결과보다 개선됩니다.
- [ ] 일반 대화나 관련 없는 요청에는 동작하지 않습니다.
- [ ] 파일을 다룬다면 공백·한글이 있는 경로에서, 도구를 쓴다면 필수 도구가 없을 때도 확인했습니다.

PR에 Windows와 macOS 각각의 확인 방법과 결과를 적으세요. 한쪽 환경이 없다면 해당 OS를 사용하는 리뷰어에게 확인을 요청하고, 두 환경의 결과가 모일 때까지 병합을 보류하세요.

PR에는 설치할 사람, 바뀐 동작, 확인 방법과 추가 권한을 적습니다. 검증과 리뷰를 거쳐 기본 브랜치에 병합되면 사용자는 카탈로그를 새로고침해 설치할 수 있습니다. 별도 서버 배포는 필요 없습니다.

## 5. 실험용을 plugins로 옮기기

`labs/`의 실험이 계속 둘 만하다고 판단되면 옮기는 PR을 엽니다. 각 스킬에 `evals/evals.json`이 있어야 하며, PR에 스킬 적용 전후 결과 비교를 적습니다. `labs/`에서 `plugins/`로 폴더를 옮기고, 플러그인과 카탈로그 양쪽에서 `lab-`과 설명의 `[실험]`을 제거합니다. `source`, 버전, 설명과 문서 링크도 갱신합니다. 리뷰에서는 사용 예의 재현 여부, 권한, 호환성 및 유지보수 담당자를 확인합니다.

이름이 바뀌면 설치 식별자도 달라집니다. 기존 사용자가 `lab-` 이름의 플러그인을 제거하고 새 이름으로 설치하도록 이전 명령을 안내하세요. 자동으로 전환되지 않습니다.
