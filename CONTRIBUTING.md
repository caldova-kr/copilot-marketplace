# 플러그인 기여 가이드

공개 저장소입니다. 내부 문서, 고객 정보, 비공개 URL, 인증 정보는 예제나 테스트 데이터에도 넣지 마세요.

## 배포 기준: Windows와 macOS 모두 지원

실험용과 정식 스킬 모두 **Windows 기본 환경(WSL 없이 PowerShell)과 macOS 터미널(zsh)**에서 같은 요청에 같은 핵심 결과를 제공해야 합니다. 두 환경 중 하나에서만 동작하면 배포하지 않습니다.

- 지침만으로 충분하다면 셸이나 파일 접근을 요구하지 마세요. 지침에 나오는 명령도 호환성 확인 대상입니다.
- 스크립트는 가급적 Python이나 Node.js로 한 번 작성하고, 필요한 버전과 두 환경의 실행 명령을 명시하세요. 셸 전용 기능이 필요하면 PowerShell과 zsh 양쪽 절차를 제공합니다.
- 경로를 문자열로 이어 붙이지 말고 `pathlib` 또는 `node:path`를 사용하세요. 공백·한글이 있는 경로는 인용하고, 드라이브 문자나 홈 경로를 고정하지 마세요. 파일은 UTF-8로 읽고 CRLF와 LF를 모두 처리하세요.
- `bash`, `sed`, `chmod`, `open`, `pbcopy` 등이 모든 환경에 있다고 가정하지 마세요. 추가 도구가 필요하면 OS별 설치 방법과 도구가 없을 때의 안내를 제공합니다.

## 1. 설치 단위 정하기

기존 플러그인에 스킬을 추가하거나, 별도로 설치할 수 있는 플러그인을 만드세요. 어떤 기능을 함께 제공할지는 제작자가 정합니다. 스킬 수에는 제한이 없습니다. 에이전트, MCP 서버, 훅을 추가한다면 [지원 형식](https://docs.github.com/en/copilot/reference/plugin-and-marketplace-reference)을 확인하고 대상 클라이언트와 권한을 명시하세요.

| 구분 | 폴더 | 플러그인 이름 예시 |
| --- | --- | --- |
| 실험 | `labs/my-plugin/` | `lab-my-plugin` |
| 정식 | `plugins/my-plugin/` | `my-plugin` |

새 아이디어는 실험용으로 시작하세요. 폴더명과 이름에는 영문 소문자, 숫자와 단어 사이의 하이픈만 사용합니다. `lab-`은 실험용 이름에만 붙입니다.

## 2. 템플릿 복사하기

저장소 루트에서 새 브랜치를 만들고 다음 예시의 `my-plugin`, `my-skill`을 원하는 이름으로 바꿔 실행하세요. 기존 경로를 덮어쓰지 않도록 먼저 확인합니다.

**Windows (PowerShell)**

```powershell
Copy-Item -Recurse templates/plugin labs/my-plugin
New-Item -ItemType Directory -Path labs/my-plugin/skills
Copy-Item -Recurse templates/skill labs/my-plugin/skills/my-skill
```

**macOS (zsh)**

```sh
cp -R templates/plugin labs/my-plugin
mkdir -p labs/my-plugin/skills
cp -R templates/skill labs/my-plugin/skills/my-skill
```

- [plugin.json](templates/plugin/plugin.json): `name`, `version`, `description`을 작성합니다. 설치 명령에 쓰이는 `name`은 카탈로그 전체에서 고유해야 합니다.
- [README.md](templates/plugin/README.md): 사용 예, 예상 결과, 외부 연결 및 권한을 설명합니다.
- [SKILL.md](templates/skill/SKILL.md): `name`을 스킬 폴더명과 일치시키고, `description`에 호출 조건을 씁니다. 본문에는 수행할 작업과 결과 예시를 적습니다. 스킬 없이 다른 구성 요소만 제공하면 `skills` 폴더는 필요 없습니다.

기존 플러그인에 스킬만 추가할 때는 스킬 템플릿만 복사하고 플러그인 설명서와 버전을 갱신하세요.

## 3. 카탈로그에 등록하기

[marketplace.json](.github/plugin/marketplace.json)의 `plugins` 배열에 아래 형식으로 추가합니다. `source`는 **저장소 루트 기준**입니다. 기존 플러그인을 변경했다면 새 항목 대신 기존 항목을 수정하세요.

```json
{
  "name": "lab-my-plugin",
  "source": "./labs/my-plugin",
  "version": "0.1.0",
  "description": "[실험] 플러그인으로 할 수 있는 일을 한 문장으로 설명합니다."
}
```

`name`과 `version`은 플러그인의 `plugin.json`과 일치해야 합니다. [플러그인 목록](README.md#플러그인-고르기)에도 링크를 추가하세요.

## 4. 검증하고 PR 열기

Python 3.9 이상에서 다음 명령으로 카탈로그, 필수 파일, 이름 중복, 경로, 스킬 헤더를 확인합니다.

**Windows (PowerShell, Python Launcher 사용)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/validate.py
.\.venv\Scripts\python.exe -m unittest discover -s scripts
```

**macOS (zsh)**

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/validate.py
python -m unittest discover -s scripts
```

GitHub Actions는 Windows와 macOS에서 위 구조 검사와 단위 테스트를 실행합니다. **CI 통과만으로 실제 스킬 동작이 검증되지는 않습니다.** 코드를 검토한 뒤 두 OS에서 각각 `copilot --plugin-dir ./labs/my-plugin`으로 새 세션을 열고 다음을 확인하세요.

- [ ] 같은 예시 요청으로 스킬이 호출되고 문서에 적힌 결과가 나옵니다.
- [ ] 일반 대화나 관련 없는 요청에는 동작하지 않습니다.
- [ ] 파일을 다룬다면 공백·한글이 있는 경로에서, 도구를 쓴다면 필수 도구가 없을 때도 확인했습니다.

PR에 Windows와 macOS 각각의 확인 방법과 결과를 적으세요. 한쪽 환경이 없다면 해당 OS를 사용하는 리뷰어에게 확인을 요청하고, 두 환경의 결과가 모일 때까지 병합을 보류하세요.

PR에는 설치할 사람, 바뀐 동작, 확인 방법과 추가 권한을 적습니다. 검증과 리뷰를 거쳐 기본 브랜치에 병합되면 사용자는 카탈로그를 새로고침해 설치할 수 있습니다. 별도 서버 배포는 필요 없습니다.

## 5. 정식으로 승격하기

실험 사용자의 피드백을 반영한 뒤 승격 PR을 엽니다. `labs/`에서 `plugins/`로 폴더를 옮기고, 플러그인과 카탈로그 양쪽에서 `lab-`을 제거합니다. `source`, 버전, 설명과 문서 링크도 갱신합니다. 리뷰에서는 사용 예의 재현 여부, 권한, 호환성 및 유지보수 담당자를 확인합니다.

이름이 바뀌면 설치 식별자도 달라집니다. 기존 사용자가 실험판을 제거하고 정식판을 설치하도록 이전 명령을 안내하세요. 자동으로 전환되지 않습니다.
