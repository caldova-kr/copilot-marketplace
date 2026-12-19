---
name: writing-korean-tech-decks
description: Builds, checks, and revises editable Korean PowerPoint decks from a deck.yaml source with one font, three text sizes, and three colors, and draws editable Azure architecture diagrams (multi-region landing zone, VNet and subnets, Private Endpoint, traffic paths) with official icons. Use when creating or updating Korean slides for technical training or for introducing Microsoft Azure, GitHub, Kubernetes, or similar technology, when the user mentions PPT, 발표 자료, 교육 자료, 장표, 슬라이드, or 덱, when the user asks to turn a TA or architecture document into a 구성도, 아키텍처 그림, or 랜딩존 그림, or when Korean slide wording sounds translated, sentence-like, or AI-generated, even if deck.yaml is not mentioned.
compatibility: Requires Python 3.9+ with python-pptx, PyYAML and Pygments (scripts/requirements.txt). LibreOffice is optional for slide previews; Playwright with an installed Edge or Chrome is optional for web page captures.
---

# 한국어 기술 발표 자료

원고 파일 `deck.yaml`이 기준 원본이다. PPT는 언제든 다시 만들 수 있는 결과물이므로 문구 수정과 재작업은 모두 원고에서 한다. 사용자가 반복해서 고쳐 온 어색한 한국어와 들쭉날쭉한 서식은 검사기가 찾아내므로, 눈대중이 아니라 검사 결과로 완료를 판단한다.

## 준비

`<skill>`은 이 스킬 폴더 경로다. 덱 폴더에 가상환경이 없으면 사용자에게 알린 뒤 만든다. pip는 PC 전역 설정(사내 패키지 프록시 포함)을 그대로 따르므로 `--index-url`을 붙이지 않는다.

**Windows (PowerShell)**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r "<skill>/scripts/requirements.txt"
.\.venv\Scripts\python.exe "<skill>/scripts/deck.py" check deck.yaml
```

**macOS (zsh)**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r "<skill>/scripts/requirements.txt"
.venv/bin/python "<skill>/scripts/deck.py" check deck.yaml
```

이하 `deck.py`는 위 방식으로 실행한다.

| 명령 | 용도 |
| --- | --- |
| `deck.py new <폴더>` | 예시 원고로 새 덱 폴더 만들기 |
| `deck.py check deck.yaml [--pptx 파일]` | 원고 규칙 검사, PPT도 함께 검사 |
| `deck.py build deck.yaml [-o 파일]` | 원고 검사 → PPT 생성 → 생성물 검사 |
| `deck.py pull 수정본.pptx deck.yaml` | PowerPoint에서 고친 내용과 원고 비교 |
| `deck.py render 파일.pptx` | LibreOffice로 슬라이드 이미지 만들기 |

종료 코드는 0(오류 없음, 주의는 있을 수 있음), 1(오류), 2(원고 형식·환경 오류)다.

## 작업 순서

체크리스트를 복사해 진행 상황을 표시한다.

```text
- [ ] 1. 목적·청중·발표 시간·핵심 결론 확인, 흐름 패턴 선택
- [ ] 2. 기존 덱·문서의 톤과 용어 확인
- [ ] 3. 공식 자료·도식·표 수집, 원문과 수치 대조, sources 기록
- [ ] 4. 슬라이드별 보여 줄 내용과 종류(kind) 정하기 → deck.yaml 작성
- [ ] 5. deck.py check → 오류 0이 될 때까지 수정
- [ ] 6. deck.py build → 생성물 검사 오류 0
- [ ] 7. 시각 검토
- [ ] 8. 피드백 반영과 규칙 누적 → 5부터 반복
```

1. 흐름은 [deck-patterns.md](references/deck-patterns.md)에서 고르고, 같은 문서의 밀도와 합치기, 근거 보여 주기 기준을 따른다. 결과 보고는 결론과 제안을 먼저 둔다.
   - 새 기술 세션·저장소 소개·개발자 온보딩은 [기술 세션 구성](references/deck-patterns.md#기술-세션과-저장소-소개)을 따른다. 별도 서식 요청이나 기준 덱이 없으면 `deck.py new`로 만든 원고의 `preset: fluent`를 `preset: session`으로 바꾼다. 글꼴·색·크기는 프리셋을 그대로 쓴다.
2. 사용자가 기존 덱을 주면 그 톤과 용어를 그대로 따른다. 기존 `.pptx`에서 시작하면 python-pptx로 슬라이드별 텍스트를 읽어 원고 초안을 만들고, 덱 폴더에 복사한 파일을 `deck.py render`로 전체 썸네일로 만들어 자주 쓰인 배치·강조 방식·이미지 위치·여백을 확인한다. 확인한 결과는 `template`·`layouts`·`preset` 선택에 반영한다.
3. 자료와 이미지는 [images.md](references/images.md)의 순서로 찾는다. Microsoft Learn과 EngHub는 MCP로 조회한다.
4. 원고를 쓰기 전에 슬라이드마다 보여 줄 핵심 내용과 표현 방식을 정한다. 내용의 성격에 맞는 종류는 [deck-patterns.md](references/deck-patterns.md#내용에-맞는-종류)를 따르고, 모든 내용을 카드나 글머리 기호로 풀지 않는다. 새 덱은 `deck.py new`로 시작한다. 필드와 슬라이드 종류는 [deck-yaml.md](references/deck-yaml.md)를 따른다. TA·아키텍처 문서를 구성도로 옮길 때는 [architecture-diagrams.md](references/architecture-diagrams.md)의 판단 기준을 먼저 확인하고, TA에 없는 구조는 지어내지 않고 묻는다.
5. `[error]`는 PPT가 깨지거나 이상하게 나오는 문제(이미지 없음, 글자 넘침, 겹침, 남은 자리표시자 등)와 사내 자료 노출이라 모두 고친다. 문체·목차·서식 규칙은 `[warn]`으로 나오는 가이드다. 기본은 고치고, 의도가 있으면 유지한 채 사용자에게 알린다.
6. 생성물 검사에서 넘침·겹침이 나오면 원고 문구를 줄이거나 슬라이드를 나눈다. 글자 크기를 바꿔 맞추지 않는다. `build`가 만든 PPT를 python-pptx 등으로 다시 고치지 않는다. 슬라이드 사이 이동 링크, 표지 목차 버튼, PowerPoint 구역처럼 스킬이 지원하지 않는 기능이 필요하면 후처리 스크립트나 원고에 없는 필드를 만들지 말고, 지원하지 않는다고 사용자에게 알린 뒤 스킬 개선으로 제안한다. 스크립트는 `assets` 이미지(캡처·자체 도식)를 만드는 데만 쓴다.
7. [visual-review.md](references/visual-review.md) 절차로 별도 에이전트가 검토하게 한다.
8. 피드백은 원고에 반영한다. 같은 유형의 지적이 다시 나오지 않도록 덱 폴더 `style.yaml`에 규칙을 추가한다([korean-style.md](references/korean-style.md#규칙-누적)). 사용자가 PowerPoint에서 직접 고쳤다면 `pull`로 차이를 받아 원고에 옮긴 뒤 다시 생성한다.

수정은 요청받은 슬라이드로 한정한다. 버전은 `version` 필드와 git으로 관리하고 `_v2`, `_final` 같은 파일 복제를 만들지 않는다.

## 한국어 작성 계약

| 위치 | 형태 | 예 |
| --- | --- | --- |
| 제목 | 주제를 드러내는 용어·명사구, 한글 20자 폭 이내(영문은 약 절반 폭). 설명은 본문으로 | `요금 플랜`, `Runner 비교` |
| 상단 섹션 | 차례(`sections`)의 이름 그대로, 같은 섹션은 같은 이름 | `실행 흐름` |
| 본문 항목 | `용어 · 핵심 구` 또는 `term`과 짧은 `text` | `KEDA 기반 · Scale to Zero` |
| 기술 용어 | 제품·서비스·API 이름은 영어 원문, 설명만 한국어 | `Managed Identity로 Key Vault 접근` |
| 발표자 노트 | 합니다체 구어 2~4문단, 앞 슬라이드와 이어지는 첫 문장 | 아래 예시 |

**예시**

- 제목: `왜 Container Apps가 필요할까요?` → `도입 배경`
- 제목: `기대 효과: 생산성, 품질, 개발자 경험` → `기대 효과`
- 제목: `Kafka 프로토콜 차이`처럼 무엇이 다른지 드러나지 않는 추상 표현 → 슬라이드가 실제로 보여 주는 대상 `Kafka와 Event Hubs 동작 비교`
- 본문: `컨테이너는 이제 애플리케이션 배포의 표준 단위입니다.` → `컨테이너 · 배포 표준 단위`
- 노트: `이 장에서는 Revision을 살펴보겠습니다.` → `설정을 바꿀 때마다 Revision이라는 불변 스냅샷이 생깁니다. 덕분에 이전 버전으로 바로 되돌릴 수 있습니다.`

청중, 목표, 부제 같은 작성 정보와 `원본 →`, `공식 기준`, `확인되지 않았습니다` 같은 메타 표현은 슬라이드에 쓰지 않는다. 세부 대조표는 [korean-style.md](references/korean-style.md)에 있다.

## 서식 계약

- 디자인은 `preset`으로 고른다: `fluent`(기본, 범용), `architecture`(서비스 구성·아키텍처), `executive`(임원 보고·제안), `report`(결과 보고서), `session`(기술 세션·워크숍). 용도에 맞으면 프리셋을 바꾸고, 새 디자인을 즉석에서 만들지 않는다.
- 글꼴 1개(`theme.font`), 글자 크기 3단계(`title`·`body`·`caption`), 색 3개(`text`·`muted`·`accent`)만 쓴다. 채우기는 같은 3색의 연한 톤이다. 바꾸려면 원고 `theme`만 고친다. 구성도(`kind: diagram`)만 예외로 연결선 의미 색(Inbound 파랑, Outbound 빨강, Private Link 회색, 로그·메트릭 보라)과 작은 이름 글자를 쓴다.
- 레이아웃은 10가지 `kind`만 반복해 쓴다. 표·카드·틀 서식을 슬라이드마다 다르게 만들지 않는다. 회사 템플릿이 있으면 `template`에 경로를 지정한다.
- 페이지 번호는 자동 필드로 들어가므로 직접 쓰지 않는다. 참고 문서는 사용한 `sources`로 자동 정리되며, 원고 마지막 슬라이드가 `kind: cover`(마감)이면 그 앞에 들어간다.
- 표지·마지막 장 사진은 템플릿에 넣어 둔 PowerPoint 스톡 이미지를 쓴다([images.md](references/images.md#표지와-마지막-장)).
- 섹션 구분 슬라이드는 섹션마다 2장 이상이 이어질 때만 만든다. 짧은 덱은 상단 섹션 이름만으로 충분하고, 본문이 15장 이상인 덱은 그런 섹션마다 앞에 둔다. 섹션 이름에 `01` 같은 번호를 붙이지 않는다.
- 미리 보기(preview) 기능은 사용자가 요청하지 않으면 다루지 않는다.

## 참고 자료

- [deck-yaml.md](references/deck-yaml.md): 원고 필드와 슬라이드 종류별 예시. 원고를 쓸 때 읽는다.
- [korean-style.md](references/korean-style.md): 어색한 표현 대조표, 용어 표기, 노트 문체, 규칙 누적 방법. 문구를 다듬을 때 읽는다.
- [deck-patterns.md](references/deck-patterns.md): 교육, 서비스 소개, 결과 보고의 흐름. 구성을 정할 때 읽는다.
- [images.md](references/images.md): 자료·이미지 출처와 MCP 조회 방법. 자료를 찾을 때 읽는다.
- [visual-review.md](references/visual-review.md): 렌더링과 시각 검토 체크리스트. build 후 읽는다.
- [architecture-diagrams.md](references/architecture-diagrams.md): `kind: diagram` 구성도의 판단 기준, 원고 형식, 공식 아이콘 준비. 구성도를 그릴 때 읽는다.
