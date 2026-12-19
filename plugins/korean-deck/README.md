# korean-deck

교육 자료나 Microsoft Azure, GitHub 같은 기술 소개 PPT를 한국어로 만들 때 쓰는 플러그인입니다. 원고 파일 `deck.yaml`을 기준으로 PPT를 다시 만들고, 어색한 한국어와 들쭉날쭉한 서식을 검사합니다. TA·아키텍처 문서를 PowerPoint에서 고칠 수 있는 Azure 구성도(멀티 리전, VNet·서브넷, Private Endpoint, 진입 경로)로 그려 같은 덱에 넣을 수도 있습니다.

## 설치와 사용

```sh
copilot plugin install korean-deck@caldova
```

- 지원 클라이언트: GitHub Copilot CLI, VS Code(에이전트 플러그인)
- 포함된 스킬: `writing-korean-tech-decks`
- 요청 예시: `사내 개발자 교육용 Azure Container Apps 소개 PPT 만들어 줘`, `이 PPT 문구가 번역투인데 다듬어 줘`, `이 TA 문서 아키텍처를 랜딩존 구성도로 그려 줘`
- 기대 결과: 덱 폴더에 `deck.yaml`과 `out/<id>.pptx`가 생기고, 검사 결과 오류가 0건입니다. PowerPoint에서 직접 고친 내용은 원고에 다시 반영할 수 있습니다.

디자인 프리셋은 원고의 `preset`으로 고릅니다.

| 프리셋 | 특징 | 용도 |
| --- | --- | --- |
| `fluent` | 흰 배경, 파란색 강조, 띠 표지 | 범용 기술 발표(기본) |
| `architecture` | 남색 표지·구분 화면, 테두리 있는 둥근 패널 | 서비스 구성·아키텍처 설명 |
| `executive` | 남색과 골드, 어두운 표지 | 임원 보고·제안 |
| `session` | 상단 덱 이름과 섹션명·하단 남색 띠, 남색 표지와 섹션 구분 | 기술 세션·워크숍·저장소 소개 |
| `report` | 촘촘한 글자 크기, 상단 섹션 태그 | 테스트 결과·운영 보고서 |

![프리셋별 표지·카드·비교 슬라이드(위에서부터 fluent, architecture, executive, session, report)](docs/presets.png)

예시 원고(`deck.py new`)를 프리셋만 바꿔 만든 결과입니다. 템플릿 레이아웃을 그대로 쓰려면 원고 `layouts`에 종류별 레이아웃 이름을 적습니다(예: `compare: Two Content`, `image: Picture with Caption`).

`이 저장소를 동료 개발자에게 소개하는 PPT를 만들어 줘`처럼 새 기술 세션이나 개발자 온보딩을 요청하면, 별도 서식이나 기준 덱이 없는 경우 스킬이 `session`을 선택합니다. [기술 세션 구성](skills/writing-korean-tech-decks/references/deck-patterns.md#기술-세션과-저장소-소개)에 따라 전체 구조는 넓은 도식으로, 비교는 표로, 대표 구현은 번호로 강조한 코드 캡처로 보여 줍니다. 직접 `deck.py new`를 실행하면 예시 원고는 여전히 `fluent`이므로 `preset: session`으로 바꿔 사용하세요.

회사나 Microsoft 공식 템플릿을 쓰려면 각자 PC의 파일 경로를 원고 `template`에 지정합니다. 공식 템플릿 파일은 이 저장소에 넣지 않습니다.

### 아키텍처 구성도

슬라이드 종류 `diagram`은 별도 원고 `architecture.yaml`로 구성도를 그립니다. 리전마다 같은 구성(구독 > 리전 > RG > VNet > 서브넷, AKS 클러스터 > 노드 풀 > Pod, VNet 밖 PaaS)을 나란히 그리고, Front Door에서 리전별 경로, Public 진입점, Private Link, 방화벽을 거치는 아웃바운드, 통합 모니터링으로 모이는 로그 흐름을 표시합니다. 서브넷 주소 범위·겹침, 예약 서브넷 최소 크기, 참조 id를 검사합니다. 원고 형식과 판단 기준은 [아키텍처 구성도](skills/writing-korean-tech-decks/references/architecture-diagrams.md)에 있고, 예시는 [example-architecture.yaml](skills/writing-korean-tech-decks/assets/example-architecture.yaml)입니다.

공식 아이콘은 저장소에 포함하지 않습니다. [Azure 아키텍처 아이콘](https://learn.microsoft.com/azure/architecture/icons/)(필요하면 [Kubernetes 아이콘](https://github.com/kubernetes/community/tree/master/icons))을 각자 받아 원고 `icons`에 폴더를 적습니다. 아이콘은 SVG로 들어가 Microsoft 365 PowerPoint와 LibreOffice에서 보이며, 폴더가 없으면 글자 아이콘으로 그리고 검사가 주의를 냅니다.

함께 쓰면 좋은 플러그인: Microsoft Learn 공식 자료와 이미지를 찾을 때 `copilot plugin install microsoftdocs/mcp`.

## Windows와 macOS에서 사용하기

| 환경 | 필수 도구 및 버전 | 설치 및 실행 방법 |
| --- | --- | --- |
| Windows (PowerShell, WSL 없이) | Python 3.9 이상(Python Launcher `py`), 선택: LibreOffice | 에이전트가 덱 폴더에 `.venv`를 만들고 `.\.venv\Scripts\python.exe -m pip install -r "<스킬 폴더>/scripts/requirements.txt"`를 실행합니다. |
| macOS (zsh) | Python 3.9 이상, 선택: LibreOffice | 에이전트가 덱 폴더에 `.venv`를 만들고 `.venv/bin/python -m pip install -r "<스킬 폴더>/scripts/requirements.txt"`를 실행합니다. |

pip는 PC의 전역 설정을 그대로 따릅니다. 사내 패키지 프록시를 쓰는 PC라면 별도 설정 없이 그 프록시를 거칩니다.

LibreOffice가 있으면 슬라이드 이미지를 만들어 화면을 확인합니다. LibreOffice에 없는 글꼴(예: 맑은 고딕)은 다른 글꼴로 바뀌어 보일 수 있으며, 최종 확인은 PowerPoint 기준입니다.

## 권한과 영향

- 덱 폴더에 `.venv`, `deck.yaml`, `assets/`, `out/`을 만들고 Python 패키지(python-pptx, PyYAML, Pygments)를 설치합니다. 전역 Python 환경은 바꾸지 않습니다.
- 이미지를 내려받을 때 Microsoft Learn, 제품 아이콘 페이지, 오픈소스 프로젝트 등 외부 사이트에 접속합니다. 구성도 아이콘은 사용자가 받은 폴더에서 읽기만 하며, 스크립트가 직접 내려받지 않습니다. 이미지 사용 기준은 Microsoft 직원 기준이며 [자료와 이미지](skills/writing-korean-tech-decks/references/images.md)에 정리되어 있습니다. 사내 자료(EngHub)는 원고에 `sharing: internal`을 지정한 덱에서만 사용합니다.
- 배포된 Azure 환경에서 구성도 초안을 만들 때만, 사용자가 요청하면 `az login` 자격으로 리소스 그룹을 읽기 전용 조회합니다(`Reader` 권한). Microsoft의 [azure-resource-lookup](https://github.com/microsoft/azure-skills) 스킬이 설치되어 있으면 그것을, 없으면 Azure CLI를 씁니다. 리소스를 바꾸지 않습니다.
- 결과는 원고의 `id` 이름으로 `out/<id>.pptx`에 저장하고, 다시 `build`하면 같은 파일을 덮어씁니다(`-o`로 지정한 파일도 같음). PowerPoint에서 고친 내용이 있으면 `build` 전에 `pull`로 원고에 반영합니다.
