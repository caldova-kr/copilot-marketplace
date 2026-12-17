# Caldova Copilot Marketplace

`caldova-kr` 구성원이 만든 GitHub Copilot 플러그인을 누구나 찾아 설치할 수 있는 공개 카탈로그입니다. **플러그인별로 선택 설치**하며, 조직에 가입하거나 카탈로그를 등록하는 것만으로는 설치되지 않습니다.

## 설치하기

플러그인을 지원하는 GitHub Copilot CLI가 필요합니다. **Windows PowerShell과 macOS 터미널에서 같은 명령**을 사용합니다. 조직에서 관리하는 계정은 허용된 마켓플레이스만 사용할 수 있습니다.

```sh
copilot plugin marketplace add caldova-kr/copilot-marketplace
copilot plugin marketplace browse caldova
copilot plugin install korean-deck@caldova
```

`korean-deck` 자리에 아래 목록에서 고른 플러그인 이름을 넣습니다. 설치 후 새 세션을 열면 플러그인의 스킬을 쓸 수 있습니다.

VS Code에서는 채팅의 **Customize → Plugins**에서 마켓플레이스 소스로 `caldova-kr/copilot-marketplace`를 추가하고 원하는 플러그인을 선택해 설치하세요. [VS Code 플러그인 안내](https://docs.github.com/en/copilot/how-tos/copilot-in-your-ide/customize-copilot/extend-copilot-with-tools-and-context/using-plugins)

## 플러그인 고르기

| 플러그인 | 설명 |
| --- | --- |
| [korean-deck](plugins/korean-deck/) | `deck.yaml` 원고로 한국어 기술 발표 PPT와 편집 가능한 Azure 아키텍처 구성도를 만들고 문체·서식을 검사합니다. |

설치 전에 해당 플러그인의 안내에서 포함된 스킬, 실행 도구, 외부 연결과 필요한 권한을 확인하세요. 이름이 `lab-`으로 시작하는 플러그인은 [labs](labs/)에 따로 두는 실험용으로, 변경되거나 사라질 수 있습니다.

## 관리하기

| 작업 | 명령 |
| --- | --- |
| 설치 목록 확인 | `copilot plugin list` |
| 카탈로그 새로고침 | `copilot plugin marketplace update caldova` |
| 플러그인 업데이트 | `copilot plugin update <플러그인>@caldova` |
| 플러그인 제거 | `copilot plugin uninstall <플러그인>@caldova` |
| 설치한 플러그인을 모두 제거한 뒤 카탈로그 해제 | `copilot plugin marketplace remove caldova` |

## 직접 만들기

모든 스킬은 실험용을 포함해 **Windows와 macOS를 지원**해야 합니다. [기여 가이드](CONTRIBUTING.md)에서 두 환경의 제작·검증 절차를 확인하고, 완성된 모습은 [예제 플러그인](labs/example/)을 참고하세요. 스킬 하나로 시작해도 되고, 관련 기능을 한 플러그인으로 묶어도 됩니다.
