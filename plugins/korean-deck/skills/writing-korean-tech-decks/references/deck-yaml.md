# deck.yaml 원고

원고 하나가 슬라이드 본문, 발표자 노트, 출처, 이미지를 모두 관리한다. `deck.py new`가 만드는 예시([example-deck.yaml](../assets/example-deck.yaml))를 고쳐 쓰는 것이 가장 빠르다.

## 최상위 필드

| 필드 | 필수 | 설명 |
| --- | --- | --- |
| `id` | ✅ | 출력 파일 이름(`out/<id>.pptx`) |
| `title` | ✅ | 덱 이름 |
| `version` | | 기본 `0.1.0`. 이력은 git으로 관리 |
| `audience` | | 작성 판단용 메모. 슬라이드에 나오지 않음 |
| `language` | | `slides`와 `notes`만 허용. 값은 각각 `ko` 또는 `en`이며 생략한 항목은 `ko`. `slide`처럼 잘못 쓴 키는 원고 형식 오류 |
| `sharing` | | `external`(기본) 또는 `internal`. 사내 자료(eng.ms) 출처는 `internal`에서만 허용 |
| `sections` | | 차례. 슬라이드 `section`은 이 이름만 쓰고 이 순서로 진행 |
| `preset` | | 디자인 프리셋: `fluent`(기본), `architecture`, `executive`, `report`, `session`. 정의는 [styles](../assets/styles/) |
| `template` | | 회사·Microsoft `.pptx` 템플릿 경로. 원고 기준 상대 경로. 공식 템플릿 파일은 저장소에 넣지 않는다 |
| `style` | | 추가 표현 규칙 파일 목록. 팀 공통 규칙에 사용 |
| `layouts` | | `template`과 함께 쓴다. 종류별 템플릿 레이아웃 이름(`compare: Two Content`, `image: Picture with Caption`, `cover: Title Slide`). `compare`는 내용 자리표시자 2개를 열로, `image`는 그림 자리표시자를 이미지 영역으로 쓴다. 없는 이름이면 있는 레이아웃 목록과 함께 오류가 난다. 지정하지 않은 종류는 자동 배치 |
| `theme` | | 프리셋 값을 덮어쓴다. `template`을 쓰면 글꼴과 색(글자·보조·강조·배경)은 템플릿 테마에서 가져오고, `theme`이 다시 덮어쓴다. `font`(1개), `sizes`(`title`·`body`·`caption`), `colors`(`text`·`muted`·`accent`), `background`(배경색, 3색에 포함하지 않음). 템플릿을 쓰면 배경은 템플릿 것을 그대로 두고, `background`를 지정했을 때만 본문 슬라이드를 그 색으로 칠한다(표지·구분 슬라이드는 템플릿 배경 유지) |
| `sources` | | 출처 id별 `title`, `url`. 오픈소스 이미지는 `license`도 적음. `group`(선택)을 적으면 참고 문서 슬라이드가 굵은 그룹 이름 아래에 문서 제목 링크를 모음 |
| `glossary` | | `preferred`와 `variants`로 선호 표기 지정 |
| `slides` | ✅ | 슬라이드 목록 |

## 슬라이드 공통 필드

`id`(영문·숫자·`-`·`_`, 바꾸지 않음), `kind`, `title`, `section`(선택), `notes`, `sources`(출처 id 목록). `id`는 PowerPoint 수정분을 원고와 대조하는 기준이므로 순서를 바꿔도 그대로 둔다.

이 문서에 없는 필드는 PPT에 나오지 않으므로 `check`가 원고 형식 오류(종료 코드 2)로 알린다. 최상위, 슬라이드, `sources` 항목, 카드·열·단계·패널·강조 표시 모두 같다. 담을 곳이 없는 내용은 노트로 옮긴다.

## 슬라이드 종류

```yaml
- {id: cover, kind: cover, title: GitHub Actions, subtitle: CI/CD 자동화 입문}   # 부제는 표지에만
- {id: closing, kind: cover, title: Q&A}                                         # 마지막에 두면 마감 슬라이드
- {id: part1, kind: section, title: 개념}                                       # 섹션당 2장 이상일 때만
# 참고 문서 슬라이드는 자동 생성: 한 장에 들어가면 한 장(본문 크기 1열 → 캡션 크기 2열 → 항목 간격 없는 2열 → 주소 줄 없이 링크된 제목만), 넘칠 때만 나눔
- id: triggers
  kind: points                     # 용어 + 짧은 설명 목록, 2~6개 권장
  items:
    - {term: schedule, text: cron 기반 예약 실행}
    - 수동 실행 · 입력값 지정
- id: concepts
  kind: cards                      # 2~4개
  cards:
    - {title: Workflow, text: .github/workflows의 YAML 파일}
    - {title: Runner, items: [GitHub 호스팅, 자체 호스팅]}
- id: runners
  kind: compare                    # 정확히 2열
  columns:
    - {title: GitHub 호스팅 Runner, items: [관리 불필요]}
    - {title: 자체 호스팅 Runner, items: [사내망 접근]}
- id: flow
  kind: steps                      # 2단계 이상, 가로 흐름
  steps:
    - {title: 빌드, text: 의존성 설치}
    - {title: 테스트, text: 단위 테스트}
- id: arch
  kind: image                      # PNG·JPG·GIF, 원본 비율 유지
  image: assets/architecture.png
  caption: Container Apps 환경 구성
  items: [VNet 통합, 내부 Ingress]  # 선택, 최대 5개
  sources: [aca-overview]          # 직접 그린 그림이면 대신 own: true
- id: compare-images
  kind: image                      # 두 장을 나란히 비교할 때. items는 쓰지 않음
  image: [assets/before.png, assets/after.png]
  caption: 왼쪽 단일 노드 · 오른쪽 클러스터
  highlights:                      # 선택, 최대 3개. 이미지 위에 강조 표시를 그림(이미지는 그대로)
    - {image: 1, box: [0.02, 0.3, 0.95, 0.2], label: 1}   # [x, y, 너비, 높이]를 이미지 대비 0~1 비율로. image는 두 장일 때 0 또는 1
    - {box: [0.1, 0.6, 0.4, 0.05], style: underline, label: 2}   # style: box(기본 테두리) 또는 underline(아래 변에 밑줄). label: 이미지 왼쪽 여백에 표시와 같은 높이로 붙는 번호(3자 이하)
- id: plans
  kind: table
  table:
    header: [플랜, 과금]
    rows:
      - [Consumption, 사용량 기반]
- id: sample
  kind: code                       # 12줄 이하는 본문 크기, 넘으면 캡션 크기
  lang: yaml                       # 선택. 상단 언어 표시줄과 구문 색(Pygments 언어 이름: java, bash, properties 등)
  code: |
    on: [pull_request]
  items: [ubuntu-latest Runner]    # 선택, 최대 3개
- id: clients
  kind: code                       # 두 코드를 나란히 비교할 때는 code 대신 panels 2개
  panels:
    - {title: Jedis, code: "RedisClient.builder()..."}
    - {title: Lettuce, code: "RedisClient.create(uri)"}
```

```yaml
- id: regions
  kind: diagram                    # 편집 가능한 Azure 구성도. 원고 형식은 architecture-diagrams.md
  diagram: architecture.yaml       # 덱 원고 기준 상대 경로
  regions: [kr]                    # 선택. 일부 리전만 크게 그릴 때
  flows: all                       # 선택. 리전 2곳 이상은 기본 cross(리전 사이 흐름만), 1곳은 all
```

구성도는 [architecture-diagrams.md](architecture-diagrams.md)의 원고(`architecture.yaml`)로 그린다. 같은 구성을 리전마다 반복해 나란히 그리고, 본문에 들어가지 않으면 글자를 줄이지 않고 오류를 낸다.

코드는 편집기처럼 Consolas 글꼴, 줄 번호, 구문 색(VS Code Light+/Dark+)으로 그린다. 구문 색은 테마 3색 규칙의 예외이고, 한글 주석은 덱 글꼴로 보인다. `lang`은 `panels`에도 함께 적용된다. 코드는 가장 긴 줄이 본문 크기로 들어가지 않거나 12줄을 넘으면 캡션 크기로 줄어든다. 여러 줄 노트는 `notes: |`로 쓰고 문단 사이에 빈 줄을 둔다.
