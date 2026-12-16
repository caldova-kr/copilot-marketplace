# 한국어 문체와 용어

슬라이드는 읽는 글이 아니라 발표를 받쳐 주는 화면이다. 화면에는 용어와 핵심 구만 두고, 설명은 발표자 노트로 보낸다.

## 대조표

| 유형 | 어색한 표현 | 다듬은 표현 |
| --- | --- | --- |
| 질문형 제목 | `GitHub Copilot이란?` | `GitHub Copilot 개요` |
| 설명 꼬리 제목 | `오토스케일링: 0개에서 N개까지` | `자동 확장` |
| 화살표 제목 | `검증 → 디스패치 → 병렬 처리` | `처리 흐름` |
| 서술형 본문 | `트래픽에 따라 자동으로 확장된다.` | `트래픽 기반 자동 확장` |
| 구호 | `"운영은 Azure에 맡긴다"` | `클러스터 운영 불필요` |
| 작성 정보 노출 | `대상: 경영진, 개발 리더` | 원고 `audience`로 이동 |
| 메타 표현 | `원본 → Azure MCP Server 소개` | `Azure MCP Server` |
| 메타 제목 | `공식 기준`, `공식 문서 핵심` | 실제 주제 이름 |
| 주제만 있는 제목 | `티어와 SKU`, `Runner 비교` | 이 장의 결론: `메모리·vCPU 비율로 고르는 4가지 티어`, `사내망 접근은 자체 호스팅 Runner` |
| 추상 제목 | `Kafka 프로토콜 차이`, `생산과 소비` | 슬라이드에 보이는 대상: `Kafka와 Event Hubs 동작 비교`, `파티션 키와 오프셋` |
| 판단 덧붙임 | `세션에서 확인되지 않아 다루지 않았습니다.` | 생략. 근거 있는 내용만 쓴다 |
| 단서 남발 | `※ 가격은 바뀔 수 있으니 확인 필요` | 필요하면 노트에서 한 번 |
| 표 재설명 | 표 아래 `Consumption은 사용량 기반입니다` | 표만 둔다 |
| 번역투 | `이미지 위생`, `정해진 제약` | `이미지 보안 점검`, `설계 제약` |

## 용어 표기

- 공식 한국어 문서의 표기를 먼저 확인한다: Microsoft Learn(`learn.microsoft.com/ko-kr`), GitHub Docs(`docs.github.com/ko`), Kubernetes 용어집(`kubernetes.io/ko/docs/reference/glossary`).
- 제품·서비스·API·설정 키 이름은 영어 원문을 쓴다. `Event Hubs`, `Managed Identity`, `runs-on`.
- 서비스명과 기술명을 구분한다. 서비스: `Azure API Management`, 기술: `OBO`, `MCP`. 같은 대상을 부를 때는 하나로 통일한다(`AI Gateway(APIM)`).
- 처음 나올 때만 병기하고(`관리 ID(Managed Identity)`), 이후에는 하나만 쓴다. 검사기는 `Kubernetes`·`쿠버네티스`처럼 섞인 표기를 경고한다.
- 이전 제품명은 쓰지 않는다. `Azure AD` → `Microsoft Entra ID`.

## 발표자 노트

- 합니다체 구어로 2~4문단을 쓴다. 슬라이드 문구를 그대로 읽지 않고 이유와 연결을 설명한다.
- 첫 문장은 앞 슬라이드에서 자연스럽게 이어진다. `이 장에서는`, `다음 장에서 살펴보겠습니다` 같은 진행 안내는 쓰지 않는다.
- 논문이나 공식 발표를 인용했다면 무엇에 관한 자료이고 어떤 시사점이 있는지 한두 문장으로 덧붙인다.
- `[핵심 메시지]` 같은 라벨과 마크다운 강조는 쓰지 않는다.

**예시**

> Application Insights는 생성형 AI 호출 기록을 일반 로그와 분리해 별도 테이블에 저장합니다. 그래서 프롬프트처럼 민감한 데이터에는 테이블 단위로 접근 권한을 따로 줄 수 있습니다.
>
> 운영팀은 기존 로그를 그대로 보고, 프롬프트 내용은 승인된 사람만 확인하는 구성이 가능합니다.

## 규칙 누적

사용자가 같은 유형의 표현을 다시 지적하면 덱 폴더 `style.yaml`에 규칙을 추가하고 `deck.py check`를 다시 실행한다. 여러 덱에서 쓸 규칙은 팀 공용 파일로 만들어 원고 `style` 목록에 경로를 적는다. 모든 사용자에게 필요한 규칙은 이 플러그인의 [ko-style.yaml](../rules/ko-style.yaml)에 PR로 기여한다.

```yaml
rules:
  - id: hygiene
    pattern: '위생'
    scope: [title, body]   # title, body, notes, all
    level: warn            # warn(가이드), error(반드시 수정), off
    reason: 번역투 표현입니다.
    suggest: 보안 점검
glossary:
  - preferred: AI Gateway(APIM)
    variants: [APIM 게이트웨이, AI 게이트웨이]
```

같은 `id`를 다시 정의하면 뒤의 정의가 앞의 정의를 대체한다. 기본 검사의 수준만 바꿀 때는 `{id: notes-paragraphs, level: off}`처럼 `level`만 적는다.
