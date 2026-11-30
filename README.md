# 🎟️ PyoCatch (표캐치)

> **캘린더 기반 능동형 AI 티켓 예매 에이전트**
>
> 스마트폰 캘린더를 딥러닝으로 분석해 사용자의 취향과 일정에 맞는 티켓을 추천하고, 시각 AI 에이전트가 포털 탐색부터 취소표 선점, 결제 정보 자동 입력까지 수행하는 하이브리드 AI 티켓 예매 비서입니다.

## ✨ 1. 프로젝트 개요

PyoCatch는 개인의 일정 데이터를 분석하는 딥러닝 추천 시스템과 웹 화면을 직접 인식하고 조작하는 시각 AI 에이전트를 결합한 프로젝트입니다.

단순히 빈 시간에 티켓을 추천하는 것을 넘어, 사용자의 기존 일정과 관련된 예약 가능 여부를 확인하고 현재 위치 및 이동 시간을 고려해 적합한 티켓을 추천합니다. 추천 결과가 마음에 들지 않는 경우에는 유사한 카테고리의 다른 일정으로 변경하거나 추천을 취소할 수 있습니다.

추천 이후에는 AI 에이전트가 예매 페이지를 탐색하고 취소표를 선점하며, 결제 정보를 자동으로 입력합니다. 최종 결제는 사용자가 직접 승인하는 Human-in-the-Loop 구조로 구현했습니다.

**주요 특징**

- 📅 **Calendar Intelligence:** 캘린더 일정 분석을 통한 사용자 취향 정보 생성
- 🎯 **Personalized Recommendation:** 취향, 빈 시간, 예약 가능 여부 및 현재 위치를 고려한 맞춤형 티켓 추천
- 🔄 **Flexible Recommendation:** 추천 일정 변경 및 취소, 유사 카테고리 기반 대체 일정 제공
- 👁️ **Dual Vision AI:** Gemini VLM과 자체 학습 Vision CNN을 활용한 웹 화면 분석
- 🤖 **Autonomous Agent:** 예매 페이지 탐색, 예매 버튼 탐지, 취소표 선점 및 결제 정보 자동 입력

## 🏗️ 2. 시스템 아키텍처

모바일 앱과 로컬 AI 서버를 분리한 하이브리드 구조로 설계했습니다.

모바일 앱은 캘린더, GPS, 사용자 인터페이스 및 최종 결제를 담당하고, 서버는 딥러닝 추론, 취향 분석, 티켓 추천 및 Playwright 기반 브라우저 자동화를 수행합니다.

```mermaid
flowchart LR
    A["📱 Mobile App<br/>React Native / Expo"]
    B["🖥️ Backend<br/>FastAPI / SQLite"]
    C["🧠 Phase 1<br/>MultiTaskCharCNN"]
    D["👁️ Phase 3<br/>Gemini VLM / Vision CNN"]
    E["🌐 Phase 2<br/>Dynamic Mock Portals"]

    A <-->|REST API / Tunnel| B
    B --> C
    B --> D
    D <--> E
```

**전체 동작 흐름**

`캘린더 동기화 → 딥러닝 일정 분석 → 취향 및 빈 시간 파악 → 맞춤형 티켓 추천 → AI 포털 탐색 → 예매 선점 → 사용자 결제 승인 → 캘린더 등록`

## 🧠 3. 핵심 AI 모델 및 성능

PyoCatch는 캘린더 일정 분석과 웹 화면 인식을 위해 자연어 분석 모델, 클라우드 VLM, 자체 학습 Vision CNN을 함께 활용합니다.

### ① AI 모델 구성

| 모델 | 활용 목적 | 주요 특징 |
|---|---|---|
| MultiTaskCharCNN | 캘린더 일정 분석 | 일정 카테고리 및 속성 4종 동시 예측 |
| Gemini VLM | 웹 화면 이해 | 클라우드 기반 멀티모달 화면 분석 |
| Custom Vision CNN | 시각 요소 탐지 | 포털 타일 분류 및 예매 버튼 좌표 예측 |

### ② MultiTaskCharCNN (Calendar NLU)

PyTorch 기반 Character-level 1D CNN으로, 캘린더 일정 제목을 분석하여 일정의 특성을 동시에 예측하는 멀티태스크 분류 모델입니다.

| 항목 | 구현 및 성능 |
|---|---|
| 구조 | Character-level 1D CNN |
| 출력 | 카테고리 7종, 여가 여부, 동행 인원, 일정 유연성 |
| 모델 크기 | 약 0.27 MB |
| 추론 속도 | 14개 일정 기준 약 1.61~1.77 ms |

**학습 데이터 및 지속 학습**

- 캘린더 일정 제목을 기반으로 일정 분류 학습 데이터 구성
- 신규 일정 데이터를 CSV에 자동 누적
- 사용자가 직접 수정한 오분류 데이터를 별도로 저장
- 사용자 교정 데이터에 10배 가중치를 적용하여 우선 학습
- 백그라운드 재학습 및 Hot-Reload를 통한 모델 무중단 교체

이를 통해 사용자의 일정 데이터가 누적될수록 분류 결과를 지속적으로 보완할 수 있도록 설계했습니다.

### ③ Dual Vision AI (Visual Agent)

웹 페이지의 시각 정보를 분석하기 위해 Gemini VLM과 자체 학습 Vision CNN을 함께 구현했습니다.

Gemini VLM은 범용적인 화면 이해를 담당하고, 자체 Vision CNN은 특정 포털의 타일 분류와 예매 버튼 좌표 예측을 담당합니다.

**모델별 성능 비교**

| 모델 | 크기 | 주요 성능 |
|---|---:|---|
| Gemini VLM | 클라우드 API | 실제 테스트 반응 속도 약 2.41초 |
| PortalTileCNN | 0.159 MB | 테스트 정확도 100%, 실제 셔플 테스트 11/12 (91.7%) |
| LocalGroundingNet | 0.392 MB | 평균 좌표 오차 9.21px, 35px 이내 명중률 100% |

**자체 Vision CNN 학습 데이터 구축**

Playwright 기반 자동화 수집기를 제작하여 자체 모의 포털의 화면을 캡처하고 학습 데이터를 생성했습니다.

- **PortalTileCNN:** 6종 포털 타일을 160×96 크기로 크롭하여 서비스 카테고리 분류 데이터 구성
- **LocalGroundingNet:** 예매 페이지 화면과 예매 버튼의 위치 정보를 활용하여 좌표 예측 및 Heatmap 학습 데이터 구성
- **Domain Randomization:** 배경, 버튼 색상, 타일 순서 및 스크롤 상태를 무작위로 변경하여 다양한 화면 환경의 학습 데이터 확보

**LocalGroundingNet 상세**

- 모델 구조: CoordConv + FiLM + Spatial Softmax Heatmap
- 단일 추론 시간: 약 2.89 ms
- 모의 예매 환경에서 측정한 에이전트 반응 속도: 약 0.06초
- 측정된 반응 속도 기준 Gemini VLM 대비 약 40배 빠른 처리

**실시간 시각화**

- AI가 분석 중인 브라우저 화면 실시간 캡처
- 탐지 대상 타겟 박스 및 확대 화면
- AI 행동 로그 타임라인
- PC 브라우저 위 빨간 점선 조준선 오버레이

## 🚀 4. 주요 기능

| 기능 | 설명 |
|---|---|
| 캘린더 분석 | 과거 60일 및 미래 21일 일정 동기화와 딥러닝 기반 취향 분석 |
| 맞춤형 티켓 추천 | 향후 14일 빈 시간대에 취향 기반 티켓 추천 및 자연어 일정 입력 |
| 예약 가능 여부 확인 | 기존 일정과 관련된 티켓의 예약 가능 여부 확인 |
| 추천 변경 및 취소 | 추천 결과가 마음에 들지 않을 경우 유사 카테고리의 다른 일정으로 변경하거나 추천 취소 |
| GPS 기반 이동 계산 | 현재 위치를 기준으로 출발역까지의 거리와 이동 시간을 계산하여 적합한 열차 선정 |
| AI 자동 예매 | 시각 AI가 포털 타일과 예매 버튼을 탐지하고 취소표 선점 및 결제 정보 자동 입력 |
| 사용자 최종 승인 | 모바일 앱에서 최종 결제를 직접 승인하고, 예매 완료 시 캘린더에 2시간 전 알람 등록 |

**안전 기능**

- 탐색 및 예매 대기 중 실시간 취소 지원
- 취소 요청 시 실행 중인 브라우저 종료
- 최종 결제 단계에 Human-in-the-Loop 적용
- 사용자가 최종 결제 권한을 직접 보유하는 구조

## 🛠️ 5. 기술 스택

| 구분 | 기술 |
|---|---|
| Mobile | React Native, Expo |
| Backend | Python, FastAPI |
| Database | SQLite |
| Deep Learning | PyTorch |
| Vision AI | Gemini Vision API, Custom Vision CNN |
| Automation | Playwright |
| Image Processing | Pillow |
| Network | Cloudflare Tunnel, Expo Tunnel |
| Geocoding | OpenStreetMap (OSM) |

## 📂 6. 프로젝트 구조

```text
PyoCatch/
├── phase1/     # 캘린더 자연어 분석, 모델 학습 및 Active Learning
├── phase2/     # 통합 포털 및 동적 모의 예매 사이트
├── phase3/     # Vision CNN 학습, 데이터 수집 및 시각 AI 에이전트
├── server/     # FastAPI 서버, SQLite DB, 추천 및 이동 시간 관리
└── app/        # React Native 모바일 앱 및 사용자 인터페이스
```

## ⚡ 7. 설치 및 실행

### ① 환경 변수 설정

프로젝트 루트에 `.env` 파일을 생성합니다.

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=YOUR_API_KEY
GEMINI_MODEL=gemini-3.1-flash-lite
```

### ② 백엔드 실행

```powershell
cd server
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

### ③ 모바일 앱 실행

```powershell
cd app
npx.cmd expo start
```

Expo Go 앱으로 QR 코드를 스캔하여 실행합니다.

### ④ 외부 네트워크 연결 (선택)

서버와 모바일 앱이 서로 다른 네트워크를 사용하는 경우 각각 터널을 실행합니다.

```powershell
# 서버 터널
cloudflared tunnel --url http://127.0.0.1:8000

# Expo 터널
npx.cmd expo start --tunnel
```

발급된 Cloudflare HTTPS 주소를 앱의 `설정 → 서버 주소`에 입력합니다.

### ⑤ 딥러닝 모델 학습

```powershell
# Phase 1
cd phase1
python train.py

# Phase 3
cd phase3
python collect_vision_data.py
python train_vision.py
```

## 🎯 8. 프로젝트 의의 및 한계

PyoCatch는 경량 딥러닝 모델, Active Learning, Computer Vision 및 AI Agent Automation을 하나의 서비스 흐름으로 통합한 프로젝트입니다.

특히 캘린더 일정 분석을 통한 개인화 추천부터 자체 Vision CNN을 활용한 웹 화면 인식, Playwright 기반 브라우저 자동화까지 연결했습니다. 또한 범용 클라우드 VLM과 자체 경량 Vision CNN의 처리 속도를 비교하고, 학습된 모델의 추론 결과를 실제 브라우저 조작으로 이어지도록 구현했습니다.

실서비스의 이용약관, CAPTCHA, 매크로 차단 및 2차 본인인증 등의 제약을 고려하여 자체 동적 모의 예매 환경에서 프로토타입을 검증했습니다. 따라서 실서비스 예매 성공을 검증한 것은 아니며, 최종 결제 권한은 사용자에게 위임하는 Human-in-the-Loop 구조를 적용했습니다.

---

<p align="center">

**🎟️ PyoCatch**

*Your Time, Your Ticket.*

</p>
