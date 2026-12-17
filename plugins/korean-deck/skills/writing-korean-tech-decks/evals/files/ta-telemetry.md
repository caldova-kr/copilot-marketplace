# 글로벌 텔레메트리 수집 플랫폼 TA (예시)

가상의 예시 문서입니다.

## 요약

- 앱 사용자의 사용 지표를 3개 리전(East US 2, North Europe, Korea Central)에서 받는다.
- 단말은 Azure Front Door로 들어오고, 계정 국가의 홈 리전 한 곳에만 저장한다. 리전 간 복제와 장애 전환은 없다.
- 북미를 먼저 오픈하고 나머지 리전은 이후에 연다.

## 리전별 구성

| 구성 요소 | 설명 |
| --- | --- |
| Application Gateway for Containers | 리전 진입점, WAF 적용. Front Door WAF는 쓰지 않음 |
| AKS (가용성 영역 3개) | Query API, Ingest API, Consumer(이벤트 처리) |
| Event Hubs | 수집 버퍼, Capture로 Storage에 저장 |
| Storage | Capture 파일. Databricks가 읽어 감 |
| Databricks | Capture 파일 적재·분석 |
| DocumentDB | 원본 저장 |
| Key Vault, Container Registry, Log Analytics | 리전 운영 |

## 글로벌 관리 영역 (North Europe)

설정 원본, 통합 모니터링(지표만 모음).
