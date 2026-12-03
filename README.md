# 🎟️ PyoCatch (표캐치)

> **캘린더 기반 능동형 AI 티켓 예매 에이전트 (Hybrid AI Agent)**
>
> 스마트폰 캘린더를 딥러닝(`MultiTaskCharCNN`)으로 분류해 여가 취향을 파악하고,  
> 추천 엔진이 빈 시간대와 이동 조건에 맞는 후보 티켓을 제안하며,  
> 설정에 따라 클라우드 VLM(`Gemini`) 또는 자체 개발 초경량 로컬 Vision CNN을 선택해 백그라운드 취소표 탐지부터 결제 직전 정보 입력까지 수행하는 AI 티켓팅 비서입니다.

---

## ✨ 1. 프로젝트 개요 및 핵심 강점

기존 티켓팅은 사용자가 매번 빈 시간을 대조하고 예매 사이트에 상주하며 취소표를 기다려야 하는 비효율이 존재합니다. **PyoCatch**는 다음 6가지 핵심 기능으로 이 과정을 자동화합니다.

1. **📅 캘린더 지능형 분류 & 추천 엔진 분리 설계**
   - 15,103건 데이터셋으로 학습한 `MultiTaskCharCNN`으로 사용자의 과거 60일·미래 21일 일정 속성을 분류하고, 추천 엔진(`recommender.py`)이 여가 취향을 집계해 캘린더 빈 시간대와 등록된 대표 티켓 카탈로그(`TICKET_CATALOG`)를 대조하여 후보 일정을 생성합니다.
2. **📍 GPS 기반 예상 이동 시간 필터링**
   - 사용자의 현재 GPS 위치와 목적지(공연장·출발역) 간 직선거리(Haversine)에 도로 보정계수(`1.3`)와 구간별 평균 속도, 안전 여유 시간(`40분`)을 반영해 예상 이동 시간을 산출하고 **예상 이동시간 기준을 충족하는 후보 일정**을 선별합니다. *(이동 시간이 필요한 오프라인 콘텐츠에만 선택 적용)*
3. **💬 조건 기반 추천 및 즉각 대체 재추천**
   - 사용자 취향과 빈 시간대에 맞는 후보 티켓을 제안하며, 추천 일정이 마음에 들지 않을 경우 피드백(`excluded_titles`)을 반영해 유사 카테고리의 대체 일정을 즉시 재추천합니다.
4. **⚡ 플러그형 Vision 백엔드 (로컬 추론 속도 최적화)**
   - 범용 화면 이해(`Gemini API VLM`)와 정해진 타겟 초고속 탐지(`자체 개발 Vision CNN`)를 동일 인터페이스로 모듈화하여, 전체 스텝 반응 속도 기준 **평균 2.41초 → 0.06초(약 40배 단축)**를 달성했습니다.
5. **🔔 백그라운드 취소표 감시 및 캘린더 자동 동기화 (Human-in-the-Loop)**
   - 에이전트가 백그라운드에서 취소표를 모니터링하다가 표가 포착되면 결제 직전 단계까지 진행한 뒤 **모바일 푸시 알림**을 보냅니다.
   - 사용자가 최종 결제를 승인하고 모의 예매 성공 상태가 확인되면 **스마트폰 캘린더에 자동 동기화(2시간 전 알람 포함)**됩니다.
6. **👁️ 모바일 앱 실시간 관제 시각화**
   - AI가 바라보는 브라우저 화면을 실시간 캡처해 모바일 앱에 전송하고, **타겟 박스·확대 화면·빨간 점선 조준선 오버레이 및 행동 로그 타임라인**으로 자동화 과정을 투명하게 시각화합니다.

---

## 🏗️ 2. 하이브리드 시스템 아키텍처 및 실행 규칙

모바일 앱(사용자 인터페이스·캘린더·GPS·실시간 관제·최종 결제 승인)과 로컬 AI 서버(딥러닝 추론·추천 엔진·Playwright 브라우저 자동화)로 역할을 분리했습니다.

```mermaid
flowchart LR
    A["📱 Mobile App<br/>React Native / Expo<br/>(캘린더 · GPS · 실시간관제 · 최종승인)"]
    B["🖥️ Backend Server<br/>FastAPI / SQLite<br/>(추천엔진 · 이동시간 · 작업스케줄링)"]
    C["🧠 Phase 1 (Local NLU)<br/>MultiTaskCharCNN<br/>(일정 4종 속성 분류)"]
    D["👁️ Phase 3 (Pluggable Vision)<br/>Gemini / Local Vision / ColorBlob<br/>(설정 기반 단일 백엔드 선택 실행)"]
    E["🌐 Phase 2<br/>Dynamic Mock Portals<br/>(무작위 셔플 · 취소표 시뮬레이션)"]

    A <-->|REST API / Tunnel| B
    B --> C
    B --> D
    D <--> E
```

### 🔌 Vision 백엔드 선택 및 실행 규칙 (`phase3/detector.py`)
`make_detector(backend)`는 동일한 인터페이스(`find_portal_tile`, `find_button`)를 구현한 3가지 인식기 중 **설정에 따라 하나의 백엔드를 선택해 포털 탐지와 버튼 탐지를 일관되게 수행하는 플러그형 구조**입니다.
- **선택 기준 (`resolve_backend`):** 실행 인자가 `"auto"`(기본값)이면 루트 `.env`의 `LLM_PROVIDER` 값을 따르며(`gemini` / `local` / `color`, 미설정 시 `color`), 인자로 직접 지정하면 해당 백엔드를 즉시 사용합니다.
  - **`gemini` (`GeminiDetector`):** 별도 학습 없이 신규 웹페이지에 좌표를 질의할 수 있는 클라우드 VLM 백엔드입니다. (429/5xx 일시 오류 시 재시도 로직 적용)
  - **`local` (`LocalVisionDetector`):** 지연 시간에 민감한 반복 취소표 선점 환경에서 외부 통신 없이 로컬 CPU 추론(`PortalTileCNN` + `LocalGroundingNet`)으로 좌표를 즉시 반환합니다.
  - **`color` (`ColorBlobDetector`):** API 키와 모델 가중치가 없는 최소 환경용 픽셀 색상 군집 기반 베이스라인입니다.
- **화면 전환 및 복구:** 클릭 수행 후 Playwright의 페이지 상태/URL 변화 및 다음 단계 DOM 요소를 확인해 진행 여부를 판별하며, 사용자 취소 요청 시 즉시 브라우저 세션을 종료합니다.

---

## 🔄 3. End-to-End 서비스 워크플로우 및 처리 원리

```mermaid
flowchart TD
    Start(["📱 앱 실행 및 캘린더 동기화<br/>(과거 60일 · 미래 21일)"]) --> NLU["🧠 Phase 1: MultiTaskCharCNN<br/>(일정 4종 속성 예측)"]
    NLU --> Profile["📊 추천 엔진: 여가 일정(kind=1)만 집계<br/>→ 카테고리별 preference_score 산출"]
    Profile --> Slot["📅 향후 14일 빈 시간대(Free-Slot) 추출"]
    
    Slot --> CheckOffline{"📍 현장 이동 필요<br/>오프라인 콘텐츠?"}
    CheckOffline -- "예 (공연·기차 등)" --> GPS["🗺️ GPS + Haversine 예상 이동시간 산출<br/>(예상 이동시간 기준 충족 후보 필터링)"]
    CheckOffline -- "아니오" --> Recommend["📋 후보 티켓 추천 (TICKET_CATALOG)"]
    GPS --> Recommend

    Recommend --> UserChoice{"👍 추천 일정 수락?"}
    UserChoice -- "아니오 (거절 피드백)" --> ReRec["🔄 excluded_titles 반영<br/>차순위·대체 일정 재추천"]
    ReRec --> UserChoice
    
    UserChoice -- "예 (예매 대기 시작)" --> Monitor["🕵️‍♂️ 백그라운드 취소표 모니터링<br/>(Playwright 브라우저 자동화)"]
    Monitor --> Found{"🎟️ 예매 가능 포착?"}
    Found -- "매진 (대기)" --> Monitor
    
    Found -- "포착!" --> BackendSelect["👁️ 선택된 Vision 백엔드 실행<br/>(gemini / local / color 중 1종)"]
    BackendSelect --> Portal["1단계: 선택 백엔드의 포털 타일 탐지 & 클릭"]
    Portal --> Button["2단계: 동일 백엔드의 예매 버튼 탐지 & 클릭"]
    Button --> AutoFill["💳 결제 직전 정보 자동 입력<br/>(실시간 조준선 관제 화면 전송)"]
    AutoFill --> Push["🔔 사용자 모바일 푸시 알림 발송"]
    
    Push --> Approve{"✅ 사용자 최종 결제 승인<br/>(Human-in-the-Loop)"}
    Approve -- "취소" --> Stop(["⏹️ 브라우저 종료 및 대기 취소"])
    Approve -- "승인 완료" --> Confirm["✔️ 모의 예매 성공 상태 확인"]
    Confirm --> CalSync(["📅 스마트폰 캘린더 자동 등록<br/>(2시간 전 알람 설정)"])
```

- **안전 승인 구조 (Human-in-the-Loop):** 금전적 오작동을 방지하기 위해 에이전트는 결제 직전 정보 입력까지만 수행하고 최종 결제 권한은 사용자에게 위임하며, 최종 예매 확정 상태 확인 후 캘린더에 일정을 등록합니다.

### 🔍 실제 입력 1건 기준 End-to-End 처리 예시 (`recommender.py` 기반)
사용자의 과거 캘린더에 `"토욜 잠실 야구 직관 / 친구 2명"`과 `"수요일 치과 진료 / 변경 불가"`가 있을 때, 추천이 만들어지는 실제 계산 흐름은 다음과 같습니다.
1. **NLU 속성 분류 (`MultiTaskCharCNN`):**
   - `"토욜 잠실 야구 직관 / 친구 2명"` ➔ 실제 모델 출력: `category=BASEBALL`, `kind=1(여가)`, `pax=1(다인)`, `flex=1(유연)` *(참고: `flex`는 분류 출력에 포함되나 현재 추천 순위·필터링 규칙에는 미반영)*
   - `"수요일 치과 진료 / 변경 불가"` ➔ 실제 모델 출력: `category=ETC`, `kind=0(의무)`, `pax=0(1인)`, `flex=0(고정)`
2. **의무 일정 제외 및 취향 점수 집계:**
   - 업무·병원 같은 의무 일정(`kind=0`)은 취향 집계에서 제외하고, **여가 일정(`kind=1`)의 빈도만 `user_profile`의 `preference_score`로 정규화**합니다. (`BASEBALL` 점수 상승)
   - 해당 카테고리 과거 일정의 `pax` 비율을 보고 선호 인원(`"2인 이상 연석"` 또는 `"1인석"`)을 추론합니다.
3. **빈 시간(Free-Slot) & 후보 필터링:**
   - 향후 14일간 평일(`18:30~22:30`), 주말(`14:00~18:00`, `18:00~22:00`) 중 기존 일정과 겹치지 않는 슬롯을 추출합니다.
   - `preference_score`가 높은 카테고리 순으로 `TICKET_CATALOG` 후보를 매칭하되, 주말 전용 여부(`weekend_only`), 기존 예정 제목 중복, 거절 피드백(`excluded_titles`), GPS 예상 이동 시간을 통과한 후보를 추천합니다.
4. **시각 에이전트 클릭 실행:**
   - 선택된 티켓의 `category_key="BASEBALL"`을 전달받아 선택된 백엔드(예: `LocalVisionDetector`)가 포털에서 야구 타일 좌표를 클릭하고, 예매 화면에서 `LocalGroundingNet`에 `target_id=6 (RESERVE_BTN)`을 주입해 예매 버튼 좌표를 클릭합니다.

---

## 📊 4. 데이터셋 구축 및 평가 방법

모든 모델에 **재현 가능한 학습·검증·테스트 분할(`Seed=42`, 70% / 15% / 15%)**을 적용했으며, NLU에는 별도 작성 문장 28건, 포털 탐지에는 동적 셔플 12회 평가를 추가했습니다.

| 데이터셋 | 파일 경로 | 총 규모 | 구성 및 라벨링 방식 | 평가 방법 및 제약 |
|---|---|---:|---|---|
| **캘린더 NLU 데이터** | `phase1/dataset.csv` | **15,103건** | 한국어 일정 제목·장소·이모지·동행 표현과 4종 속성 라벨 | • 생성기 기반 패턴과 분리된 **별도 작성 현실 문장 28건(`REALISTIC_EVAL`)**으로 OOD 일반화 검증 (오분류 2건 `metrics.json` 기록)<br>• *제약: 템플릿 기반 생성 데이터가 다수이므로 그룹 단위 분할 및 표본 확대 필요* |
| **사용자 교정 데이터** | `phase1/verified_corrections.csv` | 동적 누적 | 앱 내 사용자가 직접 수정한 오분류 교정 이력 | • 기존 오답 데이터와의 라벨 충돌 방지를 위해 중복 텍스트 자동 제거 후 학습 세트에만 반영 |
| **예매 버튼 탐지 데이터** | `phase3/vision_data/labels.csv` | **500장** | `1280×800` 고정 뷰포트 화면(`320×200` 리사이즈) + **`RESERVE_BTN` 단일 타겟** 정규화 좌표 `(cx, cy)` | • 고정 뷰포트(확대율 1x)에서 `getBoundingClientRect()`로 DOM 중심 좌표를 정규화 추출하고 경계 밖(`0.02~0.98` 이탈) 필터링<br>• `preview_grid.jpg`로 이미지 위 십자선·박스 일치를 육안 검증 (Train 350 / Val 75 / Test 75) |
| **포털 타일 분류 데이터** | `phase3/vision_data/portal_labels.csv` | **480장** | `160×96` 포털 타일 크롭 이미지 + 6종 서비스 라벨 | • **Domain Randomization** 적용 (버튼 색상·배경·타일 순서·스크롤 무작위 변형)<br>• Train 336 / Val 72 / Test 72 분할 및 별도 동적 셔플 12회 테스트 검증 |

---

## 🧠 5. 자체 AI 모델 설계, 학습 과정 및 성능 비교

### ① Phase 1: `MultiTaskCharCNN` (캘린더 NLU) 학습 및 성능

* **모델 구조:** Character-level 1D CNN (4개의 독립 Multi-Task Classification Head)
* **학습 파이프라인 (`phase1/train.py`):**
  * **Optimizer / Loss:** `AdamW` (`lr=2e-3`, `weight_decay=1e-2`) / 4개 태스크 `CrossEntropyLoss` 합산
  * **하이퍼파라미터:** `Epochs=18`, `Batch Size=64`, `Seed=42`
  * **수렴 과정 (`metrics.json`):** Epoch 1 (`train_loss=0.9069`, `val_acc=0.9976`) → **Epoch 18 (`train_loss=0.0193`, `val_acc=0.9978`)**
  * **사용자 피드백 기반 재학습 (Feedback-driven Retraining):** `train_rows = train_rows + verified_rows * 10` 방식으로 사용자 교정 데이터를 학습 세트에 **10배 복제(오버샘플링)**하여 재학습 및 Hot-Reload하는 파이프라인 구현 *(교정 전후 정량적 성능 변화 측정은 향후 과제로 분리)*

| 평가 데이터셋 | 모델 크기 | 추론 속도 (14건 일괄, 200회 평균) | 카테고리 | 여가 여부 | 동행 인원 | 일정 유연성 |
|---|---:|---:|---:|---:|---:|---:|
| **독립 Test Set (약 2,265건, 15%)** | **0.279 MB** | **1.45 ms** | **100%** | **99.91%** | **99.25%** | **100%** |
| **별도 현실 문장 (`REALISTIC_EVAL`, 28건)** | - | - | **96.43%** | **96.43%** | **100%** | **100%** |

---

### ② Phase 3: 자체 Vision CNN 설계 원리 및 학습 상세

#### `LocalGroundingNet` (`0.392 MB`) 구성 요소별 역할
모델 아키텍처는 7종 타겟 ID 임베딩(`TARGET_MAP`: `TRAIN=0`~`RESERVE_BTN=6`)을 입력받을 수 있는 조건부 구조로 설계했으나, 포털 타일 6종은 `PortalTileCNN`이 전담하므로 실제 학습·평가된 **500장 데이터 전량은 `RESERVE_BTN`(예매 버튼) 단일 타겟 탐지에 특화**하여 검증했습니다.
| 구성 요소 | 핵심 원리 및 본 프로젝트에서의 도입 이유 |
|---|---|
| **Conv2d Encoder** | `320×200` 화면에서 버튼 외곽선, 텍스트, 배경 대비 등 시각적 특징 맵 추출 |
| **CoordConv** | 입력 RGB(3채널)에 정규화된 X·Y 좌표 채널(2채널)을 결합해 위치에 민감한 공간 추론 지원 |
| **FiLM** | `target_id` 임베딩으로 `gamma`·`beta`를 생성해 특징 맵에 조건부 배율·편향 적용 |
| **Spatial Softmax** | 2D 히트맵 점수를 확률 분포로 변환한 뒤 공간 가중 평균으로 미분 가능한 실수 좌표 `(cx, cy)` 직접 회귀 |

* *검증 범위 명시:* 현재는 모든 학습 샘플이 동일한 타겟 ID(`RESERVE_BTN=6`)를 사용하므로, **타겟별 조건 전환 효과와 FiLM의 독립적인 성능 기여는 검증하지 않았습니다.**
* **학습 파이프라인 (`phase3/train_vision.py`):**
  * **Augmentation:** 밝기·대비 랜덤 변형 (`* uniform(0.88, 1.12) + uniform(-0.04, 0.04)`)
  * **Loss / Optimizer / Scheduler:** `SmoothL1Loss(beta=0.02)` / `AdamW(lr=2e-3, weight_decay=1e-4)` / `CosineAnnealingLR(T_max=20)` (`Batch Size=32`, `Epochs=20`)
  * **성능 (`vision_metrics.json`):** 독립 테스트 데이터 **75장** 기준, **원본 `1280×800` 뷰포트 환산 평균 좌표 오차 `9.21px`**, **반경 `35px` 이내 중심 거리 명중률 `100%`**, 순수 모델 단일 추론 속도 **`2.89 ms`** (CPU 100회 평균)
* **`PortalTileCNN` (`0.159 MB`):** `CrossEntropyLoss` + `AdamW(lr=2e-3)` (`Epochs=20`). 독립 테스트 **72장 분류 정확도 `100%`**, 별도 동적 셔플 환경 **12회 실전 테스트 11회 성공(`91.7%`)** 확인.

---

### ③ 자체 개발 모델 vs Gemini API VLM 성능 비교 (측정 조건 명시)

| 비교 항목 | 🌐 Gemini API VLM (클라우드) | ⚡ 자체 개발 Vision CNN (로컬 파이프라인) |
|---|---|---|
| **모델 크기 / 추론 방식** | 초거대 클라우드 모델 (외부 API 왕복 통신 필수) | **0.159 MB / 0.392 MB** (로컬 CPU 단일 프레임 즉각 추론) |
| **동일 스텝 반응 속도**<br>*(화면 캡처 → 좌표 산출 → 클릭 완료)* | • **전체 스텝 반응: 평균 2.41초**<br>*(API 요청~응답 네트워크 왕복 지연 포함)* | • **전체 스텝 반응: 평균 0.06초** (**약 40배 단축**)<br>• *순수 모델 추론: 평균 2.89 ms (CPU 100회 평균)* |
| **지표별 정확성 구분** | 별도 학습 없이 신규 화면에 좌표를 질의할 수 있으며, 신규 사이트에서의 성공률은 별도로 검증하지 않음 | • **버튼 중심 거리 명중률 (Test 75장, `1280×800` 기준):** 평균 오차 **9.21px**, 35px 내 **100%**<br>• **포털 타일 분류 정확도 (Test 72장):** **100%**<br>• **동적 셔플 실전 성공률 (12회):** **11/12 (91.7%)** |
| **단순 규칙 기반 대비 우위** | 복합 시각-언어 추론 가능 | 무작위 색상·위치 셔플 환경에서 단순 색상 규칙(`ColorBlob`)이 실패하는 반면, 로컬 모델은 안정적으로 탐지하는 사례를 확인 *(동일 조건 정량 비교는 향후 과제)* |
| **추론 비용 및 확장성** | 호출 건당 API 과금 발생 | **로컬 추론 단계의 API 호출 비용 없음** *(단, 신규 사이트 적용 시 데이터 수집·재학습 비용 발생)* |

---

## 🔧 6. 개발 중 해결한 주요 문제 (Troubleshooting)

1. **동적 모의 사이트 날짜 파라미터 불일치 해결:** `/watch` 요청 스키마에 `event_date`를 추가하고 모의 HTML(`mock_site.html`, `mock_ticket_site.html`)에 동적 라우팅(`setDynamicEventDate`)을 구현해 Playwright 테스트 검증 완료.
2. **외부 Gemini API 간헐적 지연·실패 대응:** 포털 스캔 중 클라우드 API 일시 오류(429, 5xx)에 대비해 재시도(Retry) 로직을 적용하고, 시간 민감 태스크는 로컬 Vision CNN으로 분리해 안정성 확보.
3. **UI 레이아웃·색상 변경에 따른 탐지 실패 극복:** 단순 색상 검출(`ColorBlobDetector`) 한계를 Domain Randomization + `LocalGroundingNet`으로 극복해 무작위 셔플 환경 대응.

---

## 👤 7. 프로젝트 수행 및 개인 기여도 (1인 단독 개발)

본 프로젝트는 **1인 단독 개발 프로젝트(박정은 / 2024145054)**로, 기획부터 데이터 구축, 딥러닝 모델 3종 설계·학습, 백엔드 서버, 모바일 앱 구현까지 전 과정을 단독으로 수행했습니다.

| 영역 | 단독 수행 내용 |
|---|---|
| **기획 및 아키텍처** | 캘린더 기반 능동형 AI 티켓 에이전트 서비스 기획, 플러그형 백엔드 구조 및 Human-in-the-Loop 안전 구조 설계 |
| **데이터셋 구축 & 검증** | Phase 1 15,103건 일정 데이터셋 및 28건 현실 평가 세트 구축 / Phase 3 Playwright 자동 수집기 및 980장 비전 데이터셋·시각화 검증 |
| **딥러닝 모델 개발** | PyTorch 기반 `MultiTaskCharCNN`, `PortalTileCNN`, `LocalGroundingNet` 직접 설계·학습 및 비교 실험 |
| **에이전트 & 백엔드** | FastAPI 서버, SQLite DB, GPS 예상 이동시간(`travel.py`), 추천 엔진(`recommender.py`) 및 Playwright 자동화(`agent.py`) 구현 |
| **모바일 앱 & 시각화** | React Native(Expo) 기반 캘린더 동기화, 푸시 알림, 결제 승인 UI 및 AI 실시간 조준선 관제 화면 구현 |

---

## 🛠️ 8. 기술 스택 및 프로젝트 구조

* **Environment:** Python 3.10+, Node.js 18+, PyTorch, FastAPI, SQLite, Playwright, React Native (Expo)
* **AI / Vision:** `MultiTaskCharCNN`, `PortalTileCNN`, `LocalGroundingNet` (`CoordConv`, `FiLM`, `Spatial Softmax`), Gemini Vision API

```text
2024145054_PyoCatch/
├── phase1/     # 15,103건 데이터셋, train.py, model.pt, metrics.json, 사용자 교정 재학습
├── phase2/     # 동적 셔플 및 취소표 시뮬레이션 모의 포털·예매 사이트 (HTML)
├── phase3/     # collect_vision_data.py, train_vision.py, vision_model.pt, portal_model.pt, vision_metrics.json, agent.py
├── server/     # FastAPI(main.py), SQLite(pyocatch.db), travel.py, recommender.py, jobs.py
└── app/        # React Native 모바일 앱 (캘린더 동기화, 푸시 알림, 실시간 관제, 결제 승인 UI)
```

---

## ⚡ 9. 설치 및 재현 가이드

> **안내:** 아래 ①~③ 절의 모든 명령어는 **프로젝트 루트(`2024145054_PyoCatch/`)에서 새 터미널을 열어 시작**하는 것을 기준으로 합니다.

### ① 환경 변수 및 패키지 설치
```powershell
# 루트 .env.example을 복사해 .env 생성 후 API 키 입력 (로컬 Vision만 사용 시 LLM_PROVIDER=local)
copy .env.example .env

# 백엔드 및 Phase 1/3 의존성 설치
pip install -r server/requirements.txt
pip install -r phase3/requirements.txt
playwright install chromium
```

### ② 딥러닝 모델 학습 및 성능 평가 재현
```powershell
# Phase 1 (캘린더 NLU 모델 학습 -> phase1/model.pt, phase1/metrics.json 생성)
cd phase1
python train.py

# Phase 3 (Vision 데이터 수집 및 학습 -> phase3/vision_model.pt, portal_model.pt, vision_metrics.json 생성)
cd ../phase3
python collect_vision_data.py
python train_vision.py
```

### ③ 백엔드 서버 · 모의 사이트 · 모바일 앱 실행 (새 터미널)
```powershell
# 터미널 1: 백엔드 서버 실행 (phase2 모의 포털·예매 사이트 정적 서빙 포함)
cd server
python -m uvicorn main:app --host 0.0.0.0 --port 8000

# 터미널 2: 모바일 앱 실행 (프로젝트 루트 기준)
cd app
npm install
npx.cmd expo start
```
*(외부 네트워크 연결 시 `cloudflared tunnel --url http://127.0.0.1:8000` 및 `npx.cmd expo start --tunnel` 사용 후 앱 `설정 → 서버 주소`에 입력)*

---

## 🎯 10. 프로젝트 의의 및 한계

* **의의:** 경량 NLU 모델, 사용자 피드백 기반 재학습, 자체 Vision CNN, 클라우드 VLM, 브라우저 자동화를 하나의 모바일 서비스로 통합하고 공학적 트레이드오프를 실측 검증했습니다.
* **한계:**
  1. **모의 환경 검증:** 실서비스의 CAPTCHA, 매크로 방지 정책 및 2차 본인인증 제약을 준수하기 위해 자체 동적 모의 사이트에서 검증했습니다.
  2. **지표 범위 구분:** `35px` 명중률 100%는 `1280×800` 기준 중심 거리 오차이며, 실제 버튼 내부 클릭률 및 예매 최종 도달률 지표는 추가 측정이 필요합니다.
  3. **GPS 이동 시간 산출:** 현재 위치 기준 예상 시간 산출 방식이므로, 며칠 뒤 미래 일정 추천 시에는 직전 일정의 종료 장소·시각을 연동하는 고도화가 필요합니다.
  4. **단일 타겟 특화:** `LocalGroundingNet`은 7종 타겟 임베딩을 지원하나 현재 `RESERVE_BTN` 단일 타겟(500장)에 대해서만 학습·검증되었습니다.

---

## 🔭 11. 향후 개선 방향 및 추가 실험 계획

| 분야 | 향후 개선 방향 및 추가 실험 계획 |
|---|---|
| **전체 서비스 성공률 측정** | • 모의 환경에서 취소표 발생부터 결제 대기 단계 도달까지의 반복 실행 성공률, 실패 원인 및 동일 작업 조건에서의 Gemini vs 로컬 반복 지연(평균·표준편차) 측정 |
| **NLU 평가 고도화** | • 문장 템플릿을 분리한 그룹 분할(`GroupShuffleSplit`) 평가, 클래스별 F1과 Macro-F1·혼동행렬 산출 및 키워드/TF-IDF 베이스라인 대비 비교 |
| **피드백 재학습 검증** | • 사용자 교정 데이터 10배 복제 재학습 전/후의 교정 케이스 개선율 및 기존 데이터의 성능 저하 여부 정량 측정 |
| **Vision Ablation & 지표** | • `기본 회귀` vs `CoordConv` vs `CoordConv + FiLM + Spatial Softmax` 3단계 구조별 Ablation 비교<br>• 실제 버튼 내부 클릭률, 오클릭률, 화면 전환 성공률 및 `ColorBlob` 대비 동일 조건 정량 비교 |
| **이동 시간 & 일정 연동** | • 실시간 대중교통 API 연동 및 미래 일정의 직전 일정 종료 장소 기반 이동 시간 계산 고도화 |

---

<p align="center">

**🎟️ PyoCatch**

*Your Time, Your Ticket.*

</p>
