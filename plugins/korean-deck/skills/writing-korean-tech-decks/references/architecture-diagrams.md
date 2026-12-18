# 아키텍처 구성도

TA(Technical Architecture) 문서나 아키텍처 초안을 Azure 랜딩존 관점의 구성도로 옮길 때 읽는다. 결과는 PowerPoint에서 고칠 수 있는 도형·아이콘·연결선이며, 덱 안의 `kind: diagram` 슬라이드로 들어간다.

## 목차

- [그리기 전 판단](#그리기-전-판단)
- [기존 환경에서 시작](#기존-환경에서-시작)
- [원고 작성](#원고-작성)
- [표현 규칙](#표현-규칙)
- [공식 아이콘 준비](#공식-아이콘-준비)
- [자주 받는 지적](#자주-받는-지적)

## 그리기 전 판단

구성도는 TA에 있는 것을 보여 주는 그림이다. 없는 구조를 채워 넣으면 검토자가 무엇이 확정이고 무엇이 제안인지 구분하지 못한다.

| 판단 | 기준 |
| --- | --- |
| 네트워크 토폴로지 | TA나 사용자가 말하지 않았으면 **리전별 단일 VNet**. 허브&스포크, Peering, 별도 Connectivity 구독은 근거가 있을 때만 |
| 구독·RG | 사용자에게 확인한다. 확인 전 기본은 구독 1개, 리전별 RG 1개 |
| 이름 | [CAF 명명 규칙](https://learn.microsoft.com/azure/cloud-adoption-framework/ready/azure-best-practices/resource-naming) `<약어>-<워크로드>-<환경>-<리전>-<###>`. 원고 `naming`으로 바꿀 수 있다 |
| 멀티 리전 | 같은 구성을 리전 수만큼 나란히 그린다. 작아져도 겹친 카드로 줄이지 않는다 |
| 리전 간 트래픽 | 분산인지 홈 리전 고정인지 확인한다. 데이터 레지던시(GDPR 등)로 계정 국가별 리전에 고정하면 Front Door에서 리전마다 **별도 경로**를 그리고 `tag`에 대상(예: 북미 계정)과 오픈 단계를 적는다 |
| 공개 노출 | 인터넷에서 직접 닿는 진입점만 `public: true`. WAF가 어디에 붙는지 확인한다(Front Door WAF를 끄고 AGC에 WAF를 두면 AGC가 Public) |
| 제안 | TA에 없지만 랜딩존으로 필요한 것(Firewall, Bastion, DNS 등)은 `proposed: true`로 파란 글자 |
| 한 곳에 모이는 리소스 | 통합 모니터링, 설정 원본처럼 리전 하나에만 두는 것은 TA의 영역 이름(예: 글로벌 관리 영역)만 보고 리전을 정하지 않는다. 어느 리전에 모이는지 확인한다 |
| 근거 | 항목마다 TA 어디에서 왔는지 원고에 주석(`# TA 3.2`)으로 남긴다. TA 표현에서 추정한 것은 그리기 전에 확인하고, TA에 없는 것은 `proposed` |
| 미확정 앱 동작 | 설정 동기화 주기처럼 확정되지 않은 동작은 인프라 구성도에 넣지 않는다 |

결정이 필요한 항목은 그림에 넣지 말고 사용자에게 묻는다. 예: "북미를 먼저 오픈하면 한국의 통합 모니터링도 함께 열어야 하나요?"

표현 방식(배치, 화살표, 묶는 방법)은 말로 묻기보다 바꿔서 `deck.py render` 이미지를 보여 주고 의견을 받는다. 그림을 봐야 판단할 수 있는 경우가 많다.

## 기존 환경에서 시작

TA 대신(또는 TA와 함께) 이미 배포된 Azure 환경이나 IaC(Bicep, Terraform, ARM)가 있으면 그것으로 `architecture.yaml` 초안을 만든다. 초안은 사용자에게 보여 TA·의도와 다른 점(테스트용 리소스, 빠진 리전)을 확인한 뒤 그린다. 실제 구성과 그림이 다르면 그림만 보고는 알 수 없기 때문이다.

- **IaC**: 파일을 직접 읽어 VNet·서브넷 주소, 리소스 종류, Private Endpoint 대상을 옮긴다.
- **배포된 환경**: Microsoft 공식 스킬 [azure-resource-lookup](https://github.com/microsoft/azure-skills)이 설치되어 있으면 그 스킬로 리소스 그룹의 리소스 목록을 조회한다. 없으면 Azure CLI로 읽기만 한다. 두 OS에서 명령이 같다.

```sh
az resource list -g <리소스 그룹> --query "[].{name:name, resourceType:type, location:location}" -o table
az network vnet list -g <리소스 그룹> --query "[].{name:name, cidr:addressSpace.addressPrefixes, subnets:subnets[].{name:name, prefix:addressPrefix || addressPrefixes[0]}}" -o yaml
az network private-endpoint list -g <리소스 그룹> --query "[].{name:name, target:privateLinkServiceConnections[0].privateLinkServiceId}" -o table
```

필요 권한은 리소스 그룹 `Reader`다. 조회는 사용자의 `az login` 자격으로 Azure에만 요청하고, 결과는 원고 초안에만 쓴다. 구독 ID, 리소스 ID, 공인 IP는 그림에 넣지 않는다.

## 원고 작성

[example-architecture.yaml](../assets/example-architecture.yaml)을 덱 폴더에 `architecture.yaml`로 복사해 고친다. 슬라이드에서는 그 파일만 가리킨다.

**Windows (PowerShell)**: `Copy-Item "<skill>/assets/example-architecture.yaml" architecture.yaml`

**macOS (zsh)**: `cp "<skill>/assets/example-architecture.yaml" architecture.yaml`

```yaml
- id: regions
  kind: diagram
  title: 멀티 리전 구성
  diagram: architecture.yaml        # 덱 원고 기준 상대 경로
  regions: [kr]                     # 선택. 일부 리전만 크게 그릴 때
  flows: all                        # 선택. all: 리전 안 흐름까지, cross: 리전 사이 흐름만
  notes: |
    리전마다 같은 구성을 두고 Front Door가 계정 국가에 따라 홈 리전으로만 보냅니다.
```

| 필드 | 설명 |
| --- | --- |
| `workload`, `environment`, `naming` | RG·VNet 이름. 기본 `naming`은 `{type}-{workload}-{environment}-{location}-001` |
| `subscription` | 모든 리전을 감싸는 구독 상자 이름. 없으면 구독 상자를 그리지 않음 |
| `icons` | 공식 아이콘 폴더 목록. 원고 기준 상대 경로 또는 `~`로 시작하는 경로 |
| `global` | 맨 위 Internet · Global 띠의 항목(사용자, Front Door, DNS) |
| `regions` | `id`, `location`(Azure 리전 이름), `label`, `cidr`, `tag`, `highlight`(빨간 태그) |
| `vnet.id` | 선택. `links`에서 VNet 전체를 가리킬 때(예: VNet → Azure Monitor 진단 로그) |
| `vnet.rows` | 줄마다 서브넷 목록. `size`는 접두사 길이, `at`은 VNet 안에서 그 크기 블록의 순번(0부터). 리전 CIDR에서 서브넷 주소를 계산한다. `udr: true`면 서브넷 오른쪽 위에 경로 테이블(UDR) 아이콘 |
| 서브넷 `items` | 아이콘 항목, `group`(묶음, `style: api` 또는 `worker`), `cluster`(AKS 클러스터). 목록 안의 목록은 위아래로 쌓는다 |
| `cluster`, `pools` | `{cluster: AKS, pools: [{pool: System node pool, items: [...]}]}`. 클러스터 상자 안에 노드 풀(점선)을 나란히, 노드 풀 안에 Pod(아이콘 항목이나 `group`)를 둔다. 클러스터·노드 풀에도 `id`를 달 수 있다 |
| `groups` | VNet 밖, 같은 RG 안의 묶음. 한 줄에 여러 묶음을 두려면 목록으로. `name`이 없으면 상자 없이 아이콘만 그린다. `only: [eu]`는 그 리전에만 |
| `flows` | 묶음 안 항목끼리의 흐름 `[from, to]`(예: Event Hubs → Storage) |
| `routes` | `global` 항목에서 리전 항목으로. 리전마다 엇갈리지 않는 별도 경로가 리전 왼쪽 통로로 들어와 대상 서브넷(묶음) 경계에서 멈춘다. 대상은 줄의 첫 서브넷이나 첫 묶음에 둔다(진입점은 왼쪽) |
| `links` | 리전 안 연결. `type`: `inbound`(파랑), `outbound`(빨강), `both`(검정 양방향), `data`(파란 점선), `private`(회색 점선, Private Link), `telemetry`(보라 점선, 로그·메트릭) |
| `egress` | `{from: fw, name: Internet}`. 리전 밖으로 나가는 곳. `from` 아이콘에서 오른쪽으로 곧게 리전 밖 태그까지 빨간 선을 긋는다. `from`은 VNet 줄의 마지막 서브넷(또는 그 안 항목) |
| `collect` | `[{from: mon, to: hub}]`. 리전마다 있는 묶음에서 한 리전에만 있는(`only` 1곳) 묶음으로 모은다. 다른 리전에서는 블록 아래 통로를 지나 모이는 곳 아래로 들어간다. 둘 다 `groups` 마지막 줄에 둔다 |

아이콘 항목은 `icon`, `name`과 선택 필드 `id`, `pe`(PE 배지), `waf`(WAF 배지), `public`(Public 태그), `proposed`(제안)를 쓴다. `icon`은 별칭(`front-door`, `agc`, `waf`, `aks`, `firewall`, `bastion`, `key-vault`, `storage`, `acr`, `log-analytics`, `pe`, `documentdb`, `managed-redis`, `databricks`, `k8s-service`, `k8s-deployment` 등) 또는 아이콘 파일 이름(`azure-cosmos-db`처럼 `icon-service-` 뒤를 소문자·하이픈으로)이다.

구성도 글자의 원본은 `architecture.yaml`이다. PowerPoint에서 구성도 글자를 고쳤다면 `deck.py pull`이 `diagram (architecture.yaml)` 항목으로 바뀐 글자를 알려 주므로, 그 이름을 `architecture.yaml`에 옮긴 뒤 다시 만든다.

화살표는 그림마다 역할을 나눈다. 리전 2곳 이상을 나란히 그리면 기본(`flows: cross`)으로 리전 사이 흐름만 그린다: `routes`(Front Door에서 리전마다 가는 경로)와 `collect`(다른 리전에서 모이는 곳으로). 리전 안 구성은 배치(서브넷, 클러스터 > 노드 풀, UDR 아이콘)로 보인다. 리전 1곳을 그리면 기본(`flows: all`)으로 `links`, `flows`, `egress`까지 모두 그린다. 그래서 덱은 보통 리전 전체 개요 1장과 리전별 상세 장으로 나눈다.

`deck.py check`가 주소와 참조를 검사한다. 만든 PPT에서는 연결선이 관계없는 아이콘이나 이름 위를 지나면 `diagram-crossing` 주의를 낸다. PowerPoint에서 도형을 옮긴 뒤 `check --pptx`로 다시 확인할 수 있다. 본문에 들어가지 않거나 아이콘 칸이 아이콘보다 좁으면 `build`가 글자를 줄이지 않고 오류를 낸다. 서브넷 `width`나 묶음 수를 조정하거나 `regions`로 나눠 그린다. 리전 CIDR 겹침, VNet 밖 서브넷, 서브넷끼리 겹침, AzureFirewallSubnet·AzureBastionSubnet /26 미만, GatewaySubnet /27 미만, AGC 서브넷 /24 미만, 없는 id 참조는 오류다.

## 표현 규칙

엔진이 지키는 것과 원고에서 지킬 것을 나눈다.

엔진이 하는 일:

- 포함 관계를 상자 모양으로 구분한다: 구독(연파랑 바탕) > 리전(점선) > RG(회색 실선) > VNet(파란 굵은 실선) > Subnet(파란 점선). 쓰인 표시만 범례에 넣는다.
- 연결선은 Learn 참조 아키텍처처럼 직선 또는 직각으로 꺾는다. 대각선 부채꼴을 쓰지 않는다.
- 리소스 아이콘은 같은 크기, Kubernetes 객체(Service, Deployment, Pod)는 한 단계 작게 그린다.
- 연결선 양 끝인 항목은 이름을 아이콘 아래에 둔다. 옆으로 나가는 선이 이름을 지나지 않는다.
- 본문 영역에 들어가지 않으면 글자를 줄이지 않고 오류를 낸다. 리전 수가 적으면 아이콘과 글자를 키운다.

원고에서 지킬 것:

- 글자는 서비스 이름, 리소스 이름, CIDR, 짧은 태그만. 설명 문장, 화살표 설명, 숫자로 된 개수(`PE × 7`)는 넣지 않는다. 개수는 바뀌면 그림을 다시 고쳐야 한다.
- PE는 `snet-pe`에 아이콘 하나만 둔다. PE로 붙는 PaaS가 한 줄에 모여 있으면 `snet-pe` → PaaS 줄 `private` 화살표 하나로 보이고, 섞여 있으면 연결된 서비스에 `pe: true` 배지를 단다. 서비스마다 PE를 따로 그리지 않는다.
- AKS는 [Learn AKS 기준 아키텍처](https://learn.microsoft.com/azure/architecture/reference-architectures/containers/aks/baseline-aks)처럼 클러스터 > 노드 풀(System, User) > Pod로 그린다. 노드(VM) 아이콘을 Pod 옆에 두지 않는다. 사용자 워크로드는 User 노드 풀에, 인그레스 컨트롤러 같은 시스템 Pod는 System 노드 풀에 둔다. Pod는 성격으로 묶는다(API, Worker).
- 아웃바운드는 [Learn 송신 제한](https://learn.microsoft.com/azure/aks/limit-egress-traffic)처럼 AKS 서브넷 `udr: true` → `AzureFirewallSubnet`으로 `outbound` 링크 → `egress`로 Internet. 방화벽 서브넷은 VNet 줄의 마지막에 둔다.
- VNet 밖 PaaS는 Learn처럼 데이터·운영 같은 분류 상자 없이 한 줄로 둔다(`name` 없는 묶음). ACR도 이 줄에 둔다.
- 거버넌스(Entra ID, Management Group, Policy, Defender) 띠는 아키텍처 보기에는 넣지 않는다.
- 리전 전용 리소스(예: 한국에만 있는 통합 모니터링)는 같은 자리 묶음을 `only`로 나눠 블록 모양을 리전마다 같게 둔다. 별도 구독이나 관리 영역으로 만들지 않는다.
- 모니터링은 모이는 방향으로 그린다: 리전마다 Azure Monitor 묶음에 VNet과 PaaS 줄에서 `telemetry` 링크, 통합 모니터링이 있으면 `collect`로 다른 리전에서 그곳으로.

## 공식 아이콘 준비

[Azure 아키텍처 아이콘](https://learn.microsoft.com/azure/architecture/icons/) 압축 파일과, 필요하면 [Kubernetes 아이콘](https://github.com/kubernetes/community/tree/master/icons)(Apache-2.0 또는 CC BY 4.0)을 받아 원고 `icons`에 폴더를 적는다. 아이콘은 저장소나 덱 폴더에 커밋하지 않는다. 폴더가 없으면 글자 아이콘으로 그리고 `check`가 주의를 낸다.

**Windows (PowerShell)**

```powershell
$zip = "$env:USERPROFILE\Downloads\azure-icons.zip"
Invoke-WebRequest "<아이콘 페이지의 다운로드 링크>" -OutFile $zip
Expand-Archive $zip "$env:USERPROFILE\Downloads\Azure_Public_Service_Icons"
```

**macOS (zsh)**

```sh
curl -L -o ~/Downloads/azure-icons.zip "<아이콘 페이지의 다운로드 링크>"
unzip -q ~/Downloads/azure-icons.zip -d ~/Downloads
```

아이콘은 SVG 원본으로 넣는다. Microsoft 365 PowerPoint와 LibreOffice가 SVG를 그리고, PNG 대체 이미지는 투명하다. 아이콘 사용 조건: 자르거나 회전·변형하지 않고, 서비스 이름을 아이콘 가까이에 둔다. 제품 아이콘은 그 제품을 나타낼 때만 쓴다.

## 자주 받는 지적

| 지적 | 원인 | 고치는 법 |
| --- | --- | --- |
| VNet과 Subnet이 구분되지 않음 | 서브넷만 그리고 VNet 경계가 없음 | `vnet.rows`로 서브넷을 VNet 안에 넣는다(엔진이 VNet 상자를 그림) |
| RG가 어디까지인지 모름 | RG를 이름표로만 표시 | 리전별 RG 하나가 VNet과 묶음을 감싼다 |
| 화살표가 어색함 | 대각선 부채꼴 | `links`·`routes`로만 연결하고 수동 선을 긋지 않는다 |
| 세 리전이 트래픽을 나눠 받는 것처럼 보임 | 줄기 하나에서 세 갈래 | `routes`가 리전마다 별도 경로를 만든다. `tag`에 대상 국가를 적는다 |
| 무엇이 확정인지 모름 | TA에 없는 구성을 같은 색으로 그림 | `proposed: true` |
| 글자가 너무 많음 | 설명을 그림에 씀 | 설명은 발표자 노트로 |
| 노드 풀과 Pod 배치가 어색함 | 노드(VM) 아이콘과 Pod를 나란히 그림 | `cluster` 안 `pools`에 Pod를 넣는다 |
| 방화벽이 아웃바운드를 관리하는지 안 보임 | 방화벽이 연결 없이 서브넷에만 있음 | `udr: true`, AKS → 방화벽 서브넷 `outbound`, `egress` |
| 데이터·운영·관리 영역 구분이 낯섦 | Learn에 없는 분류 상자 | `name` 없는 묶음으로 PaaS를 한 줄에, 리전 전용은 `only` |
| 모니터링이 흩어져 보임 | 로그 흐름이 없음 | `telemetry` 링크와 `collect` |
| 화살표가 그림을 해침 | 리전 안 흐름이 리전 수만큼 반복됨 | 개요는 `flows: cross`(기본), 리전 안 흐름은 `regions: [kr]` 상세 장으로 |
