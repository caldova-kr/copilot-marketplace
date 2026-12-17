---
name: my-skill
description: Describes in third person what this skill does in one sentence. Use when the user asks for the task, mentions 사용자가 실제로 쓰는 한국어 표현, or a related keyword.
---

# 스킬 제목

frontmatter의 `name`·`description`, 이 제목, 아래 예시를 실제 작업에 맞게 모두 바꾼다.

이 스킬이 해결하는 문제를 한두 문장으로 적는다. 에이전트가 이미 아는 일반 지식은 빼고, 이 작업에서만 필요한 판단 기준과 그 이유를 쓴다.

## 작업 순서

다음 체크리스트를 복사해 진행 상황을 표시한다.

```text
- [ ] 1. 입력과 작업 범위 확인
- [ ] 2. 작업 수행
- [ ] 3. 결과 검증 → 문제가 있으면 고치고 다시 검증
```

명령이나 경로가 운영체제마다 다르면 Windows(PowerShell)와 macOS(zsh) 절차를 나눠 적는다.

## 예시

**입력:** 사용자가 실제로 할 요청

**출력:** 기대하는 결과 형식

## 참고 자료

- `references/details.md`: 상세 규칙이 필요할 때 읽는다. 파일을 만들면 상대 경로 링크로 바꾸고, 필요 없으면 이 절을 지운다.
