# 자료와 이미지

직접 그린 그림보다 공식 도식과 공개 이미지를 먼저 쓴다. 이미지는 원본 그대로(자르거나 늘리지 않고) 넣고, 사용한 출처는 `sources`에 기록한다. 출처는 마지막 참고 문서 슬라이드에 자동으로 정리된다.

## 사용할 수 있는 출처

| 출처 | 조회 방법 | 조건 |
| --- | --- | --- |
| Microsoft Learn | Learn MCP 서버 | 페이지에 공개된 이미지와 도식 |
| EngHub | EngHub MCP 서버 | 사내 전용. 원고에 `sharing: internal` 필요 |
| 오픈소스 프로젝트 | 웹 | 라이선스가 사용을 허용할 때. `sources`에 `license` 기록(예: kubernetes.io 문서는 CC BY 4.0) |
| 직접 만든 그림 | | 상자·화살표 위주의 단순한 구성도. 슬라이드에 `own: true` |

## Microsoft Learn

Microsoft Learn 조회는 `microsoft-docs` 스킬의 지침을 따른다. 코드 예시는 `microsoft-code-reference` 스킬을 따른다. 두 스킬과 Learn MCP 서버는 공식 플러그인에 들어 있다. 설치되어 있지 않으면 사용자에게 설치를 안내한다.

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

## EngHub

EngHub MCP 서버가 연결되어 있으면 `search`로 문서를 찾고 `fetch`로 본문과 이미지를 확인한다. EngHub 관련 스킬이 설치되어 있으면 그 지침을 따른다. 사내 인증이 필요한 이미지를 받지 못하면 사용자에게 파일 저장을 요청한다. EngHub 자료가 들어간 덱은 `sharing: internal`로 두며, 외부 공유용 덱에는 공개 자료로 대체한다.

## 형식

- PNG, JPG, GIF만 넣을 수 있다. SVG는 PNG로 변환해 넣는다.
- 해상도가 낮은 캡처보다 원본 이미지 파일을 쓴다.
- 도식 안의 글자는 원본 그대로 두고, 설명은 슬라이드 본문이나 노트에 쓴다. 직접 만든 그림도 글자는 라벨 수준으로 둔다.
