# 자료와 이미지

직접 그린 그림보다 공식 도식과 아이콘을 먼저 쓴다. 이미지는 원본 그대로(자르거나 늘이지 않고) 넣고, 사용한 출처는 `sources`에 기록한다. 출처는 참고 문서 슬라이드에 자동으로 정리된다. 아래 기준은 이 마켓플레이스 구성원이 Microsoft 직원이라는 전제다.

## 출처별 기준

| 출처 | 쓰는 곳 | 조건 |
| --- | --- | --- |
| Microsoft Learn 문서의 그림·도식 | 개념·아키텍처 슬라이드 | 페이지 제목과 URL을 `sources`에 기록하고 `license: CC BY 4.0`. 제3자 자료이거나 그림에 별도 저작권 고지가 있으면 그 조건을 따름 |
| [Azure Architecture Center](https://learn.microsoft.com/azure/architecture/) 참조 아키텍처 SVG·Visio | 아키텍처 슬라이드 | 원본 그대로, 출처 페이지 기록 |
| 제품 아이콘: [Azure](https://learn.microsoft.com/azure/architecture/icons/), [Power Platform](https://learn.microsoft.com/power-platform/guidance/icons), [Dynamics 365](https://learn.microsoft.com/dynamics365/get-started/icons), [Entra](https://learn.microsoft.com/entra/architecture/architecture-icons), [Fabric](https://learn.microsoft.com/fabric/fundamentals/icons) | 다이어그램·구성 설명 | 변형·회전·장식용 사용 금지, 아이콘 옆에 제품명 표기. Entra 아이콘은 마케팅 자료에 쓰지 않음 |
| [Fluent System Icons](https://github.com/microsoft/fluentui-system-icons) | 범용 픽토그램 | MIT 라이선스. 덱을 배포할 때 저작권 고지와 MIT 허가 문구 전문을 부록 슬라이드나 함께 배포하는 LICENSE 파일에 넣음. 제품 로고 대신 쓰지 않음 |
| PowerPoint 스톡 이미지 | 표지·마지막 장 | 아래 [표지와 마지막 장](#표지와-마지막-장) 방식으로만 사용 |
| 오픈소스 프로젝트 이미지 | 개념 설명 | 라이선스가 허용할 때. `sources`에 `license` 기록(예: kubernetes.io 문서는 CC BY 4.0) |
| 오픈소스 도구 화면 | 운영 도구 소개 | 공식 저장소에 공개된 스크린샷을 원본 그대로. `sources`에 저장소와 `license` 기록(예: Redis Insight는 SSPL) |
| EngHub | 사내 운영·설계 자료 | 사내 전용. 원고에 `sharing: internal` 필요 |
| 직접 만든 그림 | 공식 도식이 없을 때 | 상자·화살표 위주의 단순한 구성. 슬라이드에 `own: true` |

쓰지 않는 것: Microsoft News Center 이미지(보도 목적 전용), Microsoft 로고를 장식으로 쓰는 것, 제품 아이콘을 자기 서비스 표시로 쓰는 것.

## Microsoft Learn

Microsoft Learn 조회는 `microsoft-docs` 스킬의 지침을 따르고, 코드 예시는 `microsoft-code-reference` 스킬을 따른다. 두 스킬과 Learn MCP 서버는 공식 플러그인에 들어 있으며, 없으면 사용자에게 설치를 안내한다.

```sh
copilot plugin install microsoftdocs/mcp
```

1. `microsoft_docs_search`로 서비스 개요, 아키텍처, 개념 문서를 찾는다. 한국어 표기 확인이 필요하면 `ko-kr` 문서를 연다.
2. `microsoft_docs_fetch`로 페이지를 읽고 설명과 이미지 주소를 확인한다.
3. 이미지를 덱 폴더 `assets/`에 받는다.

```powershell
Invoke-WebRequest -Uri "<이미지 URL>" -OutFile assets/aca-environment.png
```

```sh
curl -fL "<이미지 URL>" -o assets/aca-environment.png
```

4. 페이지 제목과 URL을 `sources`에 추가하고 슬라이드 `sources`에 id를 적는다.

## 표지와 마지막 장

PowerPoint 스톡 이미지(삽입 → 그림 → 스톡 이미지)는 PowerPoint 안에서 넣은 경우에만 쓸 수 있고 이미지 파일로 따로 저장하면 안 된다. 그래서 스크립트로 넣지 않고 템플릿에 한 번 넣어 둔다.

1. 사용자가 PowerPoint에서 회사 템플릿이나 빈 프레젠테이션을 열고 보기 → 슬라이드 마스터에서 표지 레이아웃에 스톡 이미지를 배경으로 넣는다. 표지 레이아웃은 `layouts.cover`에 적은 레이아웃이고, 없으면 빌더가 고르는 레이아웃이다(가운데 제목+부제 → 가운데 제목만 → 제목+본문 순).
2. 덱 폴더에 `.pptx`로 저장하고 원고에 `template`으로 지정한다. 이 파일은 공개 저장소에 올리지 않는다.
3. 표지와 원고 마지막의 `kind: cover` 슬라이드(예: `Q&A`)가 이 레이아웃을 쓴다. 참고 문서 슬라이드는 마지막 표지 앞에 들어간다.

템플릿 없이 만들면 표지는 프리셋의 색 배경만 쓴다.

## Microsoft 행사 템플릿

행사 템플릿은 저장소에 넣지 않고 링크만 안내한다. 사용자가 받은 파일을 덱 폴더에 두고 `template`으로 지정한다(`.pptx`, `.potx` 모두 가능). 빌더가 자동으로 고르는 표지 레이아웃에는 Walk-in·Closing 레이아웃의 행사 그림이 들어가지 않는다. 그 그림이 필요하면 `layouts.cover`에 해당 레이아웃 이름을 적는다. 발표가 그 행사와 관계없으면 행사 이름·로고가 슬라이드에 나오지 않게 한다.

| 출처 | 내용 | 조건 |
| --- | --- | --- |
| [Microsoft Community-Led Parties](https://github.com/microsoft/Microsoft-Community-Led-Parties/tree/main/Assets) | Ignite 2022, Build 2023 `.potx` | 행사 로고가 일부 레이아웃에 있음 |
| [dark-theme-pptx](https://github.com/olohmann/dark-theme-pptx) `assets/template.pptx` | Build·Ignite 2025 다크 세션 템플릿(BRK250) | Microsoft 소유, 단독 재배포 금지. 10×5.63인치라 글자 넘침이 잦음 |
| [PREL37 design system](https://github.com/microsoft/ignite26-PREL37/blob/main/instructor/PREL37-design-system.md) | 다크 세션 덱의 색·글자 토큰 | 템플릿 파일 없음 |

템플릿 글꼴에 한글이 없으면(Segoe UI 등) `theme.font: Malgun Gothic`을 지정한다.

## EngHub

EngHub MCP 서버가 연결되어 있으면 `search`로 문서를 찾고 `fetch`로 본문과 이미지를 확인한다. EngHub 관련 스킬이 설치되어 있으면 그 지침을 따른다. `VPN REQUIRED` 오류가 나오면 사용자에게 사내 VPN 연결과 MCP 서버 재시작을 요청한다. 인증이 필요한 이미지를 받지 못하면 사용자에게 파일 저장을 요청한다. EngHub 자료가 들어간 덱은 `sharing: internal`로 두고, 외부 공유용 덱에는 공개 자료로 대체한다.

## 화면 캡처

포털·도구 화면은 현재 제품의 화면인지 확인한다. 이전 제품 이름이나 이전 UI가 보이는 캡처(예: Azure Managed Redis 소개에 Azure Cache for Redis 화면)는 쓰지 않는다. 한 페이지에 도식이 없으면 같은 서비스의 다른 Learn 문서(빠른 시작, 기능, 구성 문서)에서 찾는다.

저장소 코드는 편집기 화면을 캡처해 실제 코드임을 보여 준다. 강조할 줄과 앞뒤 맥락이 든 연속 구간 한 장을 발표 화면에서 읽히는 크기로 잡고, 같은 파일을 두 조각으로 나누거나 두세 줄만 잘라 넣지 않는다. 강조는 캡처 위에 그리지 않고 `highlights`의 번호 상자로 얹으며, 번호별 설명은 `items`에 둔다. 파일 경로와 행 범위는 `caption`에 쓴다. 코드를 직접 다시 그린 그림은 캡처처럼 보이지 않게 `code` 슬라이드로 쓴다.

## 문서·블로그 인용

정책 변경 배경, 공식 발표, 권장 사항처럼 "누가 그렇게 말했는지"가 중요한 내용은 요약 문장 대신 원문 캡처를 보여 준다.

1. 근거 문장이 있는 문단만 캡처한다. 페이지 전체나 광고·메뉴는 넣지 않는다. 캡처는 원본 그대로 두고 그 위에 그리지 않는다.
2. 핵심 문장은 원고의 `highlights`로 표시한다. 한 장에 3개까지 문장 단위로 표시하고, 여러 줄에 걸친 문장이나 표의 행·열은 상자(`box`), 한 줄짜리 구절은 밑줄(`style: underline`)을 쓴다. 표시가 둘 이상이면 `label`로 번호를 붙이고 노트에서 번호 순서대로 설명한다.
3. `caption`에 발행처와 날짜를 쓴다(예: `2024.03 Redis 블로그`). 번역·설명은 노트에 쓴다.
4. 출처를 `sources`에 기록하고 페이지 라이선스를 `license`에 적는다(예: redis.io는 CC BY-NC-SA 4.0, Microsoft Learn은 CC BY 4.0). 비상업 조건이 있는 페이지는 짧은 인용에 그치고, 외부 배포 덱이면 사용자에게 확인한다.

`scripts/capture_page.py`가 있으면 문장으로 범위를 지정해 캡처하고 `highlights` 좌표를 출력한다. 설치된 Edge·Chrome과 `pip install playwright`가 필요하다. 없으면 브라우저의 스크린샷 기능으로 문단을 캡처하고 좌표는 눈으로 맞춘 뒤 render로 확인한다.

```sh
python scripts/capture_page.py "<URL>" assets/redis-license.png --start "<첫 문장 일부>" --end "<마지막 문장 일부>" --highlight "<강조할 문장>"
```

표는 시작·끝 문장이 든 셀의 행 전체를 잡는다. 열 제목까지 넣으려면 `--start`에 머리글 셀 문구를 주고, 열이 많으면 `--width`를 넓힌다. 슬라이드에서 읽히도록 필요한 행까지만 캡처한다.

## 형식

- PNG, JPG, GIF만 넣을 수 있다. SVG는 PNG로 변환해 넣는다.
- 해상도가 낮은 캡처보다 원본 이미지 파일을 쓴다.
- 도식 안의 글자는 원본 그대로 두고, 설명은 슬라이드 본문이나 노트에 쓴다.
