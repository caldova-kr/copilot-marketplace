# lab-korean-deck

교육 자료나 Microsoft Azure, GitHub 같은 기술 소개 PPT를 한국어로 만들 때 쓰는 실험용 플러그인입니다. 원고 파일 `deck.yaml`을 기준으로 PPT를 다시 만들고, 어색한 한국어와 들쭉날쭉한 서식을 검사합니다.

## 설치와 사용

```sh
copilot plugin install lab-korean-deck@caldova
```

- 지원 클라이언트: GitHub Copilot CLI, VS Code(에이전트 플러그인)
- 포함된 스킬: `writing-korean-tech-decks`
- 요청 예시: `사내 개발자 교육용 Azure Container Apps 소개 PPT 만들어 줘`, `이 PPT 문구가 번역투인데 다듬어 줘`
- 기대 결과: 덱 폴더에 `deck.yaml`과 `out/<id>.pptx`가 생기고, 검사 결과 오류가 0건입니다. PowerPoint에서 직접 고친 내용은 원고에 다시 반영할 수 있습니다.

디자인 프리셋은 원고의 `preset`으로 고릅니다.

| 프리셋 | 특징 | 용도 |
| --- | --- | --- |
| `fluent` | 흰 배경, 파란색 강조, 띠 표지 | 범용 기술 발표(기본) |
| `architecture` | 남색 표지·구분 화면, 테두리 있는 둥근 패널 | 서비스 구성·아키텍처 설명 |
| `executive` | 남색과 골드, 어두운 표지 | 임원 보고·제안 |
| `session` | 상단 러닝 헤더·하단 남색 띠, 남색 상단 바 카드, 남색 표지 | 기술 세션·워크숍 |
| `report` | 촘촘한 글자 크기, 상단 섹션 태그 | 테스트 결과·운영 보고서 |

![프리셋별 표지·카드·비교 슬라이드(위에서부터 fluent, architecture, executive, session, report)](docs/presets.png)

예시 원고(`deck.py new`)를 프리셋만 바꿔 만든 결과입니다. 템플릿 레이아웃을 그대로 쓰려면 원고 `layouts`에 종류별 레이아웃 이름을 적습니다(예: `compare: Two Content`, `image: Picture with Caption`).

회사나 Microsoft 공식 템플릿을 쓰려면 각자 PC의 파일 경로를 원고 `template`에 지정합니다. 공식 템플릿 파일은 이 저장소에 넣지 않습니다.

함께 쓰면 좋은 플러그인: Microsoft Learn 공식 자료와 이미지를 찾을 때 `copilot plugin install microsoftdocs/mcp`.

## Windows와 macOS에서 사용하기

| 환경 | 필수 도구 및 버전 | 설치 및 실행 방법 |
| --- | --- | --- |
| Windows (PowerShell, WSL 없이) | Python 3.9 이상(Python Launcher `py`), 선택: LibreOffice | 에이전트가 덱 폴더에 `.venv`를 만들고 `.\.venv\Scripts\python.exe -m pip install -r <스킬 폴더>/scripts/requirements.txt`를 실행합니다. |
| macOS (zsh) | Python 3.9 이상, 선택: LibreOffice | 에이전트가 덱 폴더에 `.venv`를 만들고 `.venv/bin/python -m pip install -r <스킬 폴더>/scripts/requirements.txt`를 실행합니다. |

pip는 PC의 전역 설정을 그대로 따릅니다. 사내 패키지 프록시를 쓰는 PC라면 별도 설정 없이 그 프록시를 거칩니다.

LibreOffice가 있으면 슬라이드 이미지를 만들어 화면을 확인합니다. LibreOffice에 없는 글꼴(예: 맑은 고딕)은 다른 글꼴로 바뀌어 보일 수 있으며, 최종 확인은 PowerPoint 기준입니다.

## 권한과 영향

- 덱 폴더에 `.venv`, `deck.yaml`, `assets/`, `out/`을 만들고 Python 패키지(python-pptx, PyYAML, Pygments)를 설치합니다. 전역 Python 환경은 바꾸지 않습니다.
- 이미지를 내려받을 때 Microsoft Learn, 제품 아이콘 페이지, 오픈소스 프로젝트 등 외부 사이트에 접속합니다. 이미지 사용 기준은 Microsoft 직원 기준이며 [자료와 이미지](skills/writing-korean-tech-decks/references/images.md)에 정리되어 있습니다. 사내 자료(EngHub)는 원고에 `sharing: internal`을 지정한 덱에서만 사용합니다.
- 결과는 원고의 `id` 이름으로 `out/<id>.pptx`에 저장하고, 다시 `build`하면 같은 파일을 덮어씁니다(`-o`로 지정한 파일도 같음). PowerPoint에서 고친 내용이 있으면 `build` 전에 `pull`로 원고에 반영합니다.
