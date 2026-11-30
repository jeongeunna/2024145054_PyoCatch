"""
main.py
앱이 호출하는 FastAPI 서버.

엔드포인트:
  GET  /health            서버 상태 확인
  POST /analyze           캘린더 일정 분석 (Phase 1 딥러닝: 카테고리 6종 + 인원 + 유연도)
  POST /watch             취소표 감시 시작 (Phase 3 에이전트: 포털 시각 탐색 -> 예매 선점 -> 카드 자동입력)
  GET  /jobs/{id}         감시 상태 조회 (앱이 폴링)
  POST /jobs/{id}/pay     사용자의 수동 결제 승인

실행: python -m uvicorn main:app --host 0.0.0.0 --port 8000
"""
import os
import re
import subprocess
import sys
import threading
import time
from typing import List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from jobs import JobStore, ROOT
from db import CalendarDB
from recommender import recommend_tickets
from seed_data import seed_persona
from travel import build_travel_plan, reverse_geocode

sys.path.insert(0, str(ROOT / "phase1"))
from calendar_ai import CalendarAnalyzer  # noqa: E402
from db_dataset import save_verified_sample, sync_db_to_csv  # noqa: E402
from detector import KEY_PLACEHOLDER, load_root_env, resolve_backend  # noqa: E402

load_root_env()

app = FastAPI(title="PyoCatch Server")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

analyzer = CalendarAnalyzer()
jobs = JobStore()
db = CalendarDB()

_retrain_lock = threading.Lock()
_is_retraining = False


def _trigger_background_retrain() -> bool:
    """
    새로운 일정이 dataset.csv에 추가되었을 때, 백그라운드에서 재학습을 실행하고
    완료 즉시 서버 재시작 없이 메모리의 모델(analyzer)을 새 버전으로 핫 리로드한다.
    """
    global _is_retraining
    with _retrain_lock:
        if _is_retraining:
            return False
        _is_retraining = True

    def _worker():
        global _is_retraining
        try:
            print("[AutoLearn] 새 과거 일정 반영 -> 백그라운드 재학습 시작...")
            res = subprocess.run(
                [sys.executable, "train.py"],
                cwd=str(ROOT / "phase1"),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if res.returncode == 0:
                analyzer.reload()
                print("[AutoLearn] 재학습 완료 & 서버 모델 핫 리로드(Hot-Reload) 성공!")
            else:
                print(f"[AutoLearn] 재학습 실패 (code={res.returncode}): {res.stderr[-300:]}")
        except Exception as e:
            print(f"[AutoLearn] 백그라운드 재학습 오류: {e}")
        finally:
            with _retrain_lock:
                _is_retraining = False

    threading.Thread(target=_worker, daemon=True).start()
    return True

# 카테고리별 결제 완료 후 캘린더 등록 요약 정보
TICKET_SUMMARIES = {
    "TRAIN": {"head": "KTX 107호 승차권", "dep": "서울 19:30", "arr": "부산 22:15", "seat": "4호차 7A·7B"},
    "BASEBALL": {"head": "프로야구 직관 티켓", "dep": "잠실야구장", "arr": "18:30 경기", "seat": "블루존 2매"},
    "CONCERT": {"head": "SPRING LIVE 콘서트", "dep": "올림픽 아레나", "arr": "18:00 공연", "seat": "R석 2매"},
    "MUSICAL": {"head": "뮤지컬 오페라의 밤", "dep": "샤롯데 대극장", "arr": "19:00 공연", "seat": "VIP석 2매"},
    "POPUP": {"head": "성수 캐릭터 팝업", "dep": "성수 스페이스", "arr": "14:00 2회차", "seat": "입장권 2매"},
    "CAMPING": {"head": "가평 포레스트 글램핑", "dep": "가평 휴양림", "arr": "15:00 입실", "seat": "독채 글램핑"},
}


class Event(BaseModel):
    title: str
    memo: str = ""
    location: str = ""


class AnalyzeRequest(BaseModel):
    events: List[Event]


class PaymentProfile(BaseModel):
    """앱 설정에서 등록한 시연용 결제 정보. 형식이 틀리면 에이전트가 엉뚱한 값을 치지 않도록 여기서 거른다."""
    name: str = Field(..., min_length=1, max_length=20)
    birth: str = Field(..., pattern=r"^\d{6}$")
    card_number: str = Field(..., pattern=r"^\d{16}$")
    card_expiry: str = Field(..., pattern=r"^(0[1-9]|1[0-2])/\d{2}$")
    card_pw: str = Field(..., pattern=r"^\d{2}$")


class TravelInfo(BaseModel):
    """앱에서 사용자가 선택한 이동 시간 정보. 예매 완료 안내 팝업에 그대로 쓰인다."""
    dep_station: str
    distance_km: float
    travel_min: int
    buffer_min: int
    margin_min: int = 0
    origin_address: str = ""
    leave_by: str


class TravelEstimateRequest(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    dep_station: Optional[str] = None
    desired_time: Optional[str] = Field(None, pattern=r"^\d{1,2}:\d{2}$")
    event_start: Optional[str] = None


class WatchRequest(BaseModel):
    dep_station: Optional[str] = None  # 앱이 확정한 출발역 (없으면 제목에서 추출)
    dep_time: Optional[str] = Field(None, pattern=r"^\d{1,2}:\d{2}$")
    event_date: Optional[str] = None  # 앱에서 선택한 일정 날짜(ISO 문자열 등)
    travel: Optional[TravelInfo] = None
    category_key: str = "TRAIN"
    category_name: str = "기차(KTX)"
    party_size: str = "2인 이상 연석"
    route: str = "기차(KTX)"
    event_title: str = ""
    backend: str = "auto"  # auto(.env LLM_PROVIDER 따름) | color | gemini
    shuffle: bool = True
    delay_sec: float = 3.0
    headless: bool = False
    # 없으면 에이전트가 시연용 기본값을 사용한다.
    payment: Optional[PaymentProfile] = None


def _extract_route_from_title(title: str) -> dict:
    """일정/프롬프트 문장에서 출발역·도착역·시각을 추출해 모의 티켓 사이트에 반영한다."""
    dep, arr = None, None
    m = re.search(r"([가-힣]+)역에서\s*([가-힣]+)역", title or "")
    if m:
        dep, arr = m.group(1), m.group(2)
    else:
        m2 = re.search(r"([가-힣]+)역?\s*(?:->|→)\s*([가-힣]+)역?", title or "")
        if m2:
            dep, arr = m2.group(1), m2.group(2)
    tm = re.search(r"(\d{1,2})\s*시", title or "")
    hour_str = f"{int(tm.group(1)):02d}:00" if tm else None
    return {"dep": dep, "arr": arr, "time": hour_str}


@app.get("/health")
def health():
    load_root_env()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    return {
        "ok": True,
        "llm_provider": os.environ.get("LLM_PROVIDER", "color").strip().lower(),
        "gemini_model": os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        "gemini_key_set": bool(api_key and api_key != KEY_PLACEHOLDER),
        "active_backend": resolve_backend("auto"),
    }


@app.post("/analyze")
def analyze(req: AnalyzeRequest):
    if not req.events:
        raise HTTPException(400, "events가 비어 있습니다.")
    return {"results": analyzer.analyze_many([(e.title, e.memo, e.location) for e in req.events])}


class CorrectCategoryRequest(BaseModel):
    text: str
    category_key: str
    party_size: str = "1인석"


@app.post("/analyze/correct")
def correct_category(req: CorrectCategoryRequest):
    """사용자가 팝업에서 카테고리를 직접 교정했을 때 검증 정답으로 저장하고 백그라운드 재학습한다."""
    changed = save_verified_sample(req.text, req.category_key, req.party_size)
    retrain_started = _trigger_background_retrain() if changed else False
    return {"ok": True, "saved": changed, "retrain_started": retrain_started}


@app.post("/travel/estimate")
def travel_estimate(req: TravelEstimateRequest):
    """현재 위치 -> 출발역 이동 시간을 계산하고 탈 수 있는 열차 출발 시각 후보를 돌려준다."""
    plan = build_travel_plan(req.lat, req.lng, req.dep_station, req.desired_time, req.event_start)
    # 앱이 주소를 못 얻은 경우를 위해 서버에서도 한 번 변환해 둔다.
    plan["origin_address"] = reverse_geocode(req.lat, req.lng)
    return plan


@app.post("/watch")
def watch(req: WatchRequest):
    try:
        effective_backend = resolve_backend(req.backend)
    except ValueError as e:
        raise HTTPException(400, str(e))
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if effective_backend == "gemini" and (not api_key or api_key == KEY_PLACEHOLDER):
        raise HTTPException(400, "Gemini를 쓰려면 .env 파일의 GEMINI_API_KEY에 실제 API 키를 입력해 주세요.")
    parsed = _extract_route_from_title(req.event_title)

    # 사용자가 직접 예매를 확정한 일정/카테고리를 검증된 정답 데이터로 기록(Active Learning)
    if req.event_title and save_verified_sample(req.event_title, req.category_key, req.party_size):
        _trigger_background_retrain()

    job = jobs.create(
        {
            "category_key": req.category_key,
            "category_name": req.category_name,
            "party_size": req.party_size,
            "route": req.route or req.category_name,
            "event_title": req.event_title,
            # 사용자가 앱에서 직접 고른 값이 있으면 제목 추출값보다 우선한다.
            "dep_station": req.dep_station or parsed["dep"],
            "arr_station": parsed["arr"],
            "dep_time": req.dep_time or parsed["time"],
            "event_date": req.event_date,
            "travel": req.travel.model_dump() if req.travel else None,
        },
        effective_backend,
        req.shuffle,
        req.delay_sec,
        req.headless,
        # 카드 정보는 job(앱이 조회하는 응답)에 넣지 않고 에이전트 스레드에만 넘긴다.
        payment=req.payment.model_dump() if req.payment else None,
    )
    return job


@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "작업을 찾을 수 없습니다.")
    remaining = None
    if job.get("hold_expires_at"):
        remaining = max(0, int(job["hold_expires_at"] - time.time()))
    return {**job, "remaining_sec": remaining}


class SyncEvent(BaseModel):
    id: str
    title: str
    location: str = ""
    memo: str = ""
    start_time: str
    end_time: str
    all_day: bool = False


class SyncRequest(BaseModel):
    events: List[SyncEvent]


class SeedRequest(BaseModel):
    persona: str = "baseball_fan"


class FeedbackRequest(BaseModel):
    title: str
    action: str = "dislike"  # dislike (다른 추천 요청) | dismiss (추천 취소/숨김)


@app.post("/calendar/sync")
def sync_calendar(req: SyncRequest):
    """
    스마트폰 캘린더 일정을 로컬 SQLite DB에 증분 동기화(신규/변경분만 AI 분석)하고,
    갱신된 취향 프로필과 빈 시간대 기반 맞춤 추천 결과를 함께 반환한다.
    """
    to_upsert = []
    for ev in req.events:
        ev_dict = ev.model_dump()
        if not db.needs_analysis(ev.id, ev_dict):
            continue
        res = analyzer.analyze(ev.title, ev.memo, ev.location)
        is_hobby = 1 if (res["category_key"] != "GENERAL" or res.get("is_leisure")) else 0
        to_upsert.append({
            **ev_dict,
            "category_key": res["category_key"],
            "category_name": res["category_name"],
            "is_hobby": is_hobby,
            "party_size": res["party_size"],
            "can_swap": res["can_swap"],
        })

    sync_stats = db.upsert_events(to_upsert)
    # 변경되지 않아 루프에서 건너뛴 개수도 통계에 반영
    sync_stats["skipped"] += len(req.events) - len(to_upsert)

    # DB의 신규 일정을 dataset.csv에 영구 추가하고, 추가된 경우 백그라운드 자동 재학습 트리거
    dataset_added = sync_db_to_csv()
    retrain_started = _trigger_background_retrain() if dataset_added > 0 else False

    rec = recommend_tickets(db)
    return {
        "sync_stats": sync_stats,
        "dataset_added": dataset_added,
        "retrain_started": retrain_started,
        **rec,
    }


@app.get("/recommendations")
def get_recommendations():
    """로컬 DB의 취향 프로필과 빈 시간을 분석하여 맞춤 티켓 추천 목록을 반환한다."""
    return recommend_tickets(db)


@app.post("/recommendations/feedback")
def feedback_recommendation(req: FeedbackRequest):
    """사용자의 추천 피드백(싫다/다른 일정 추천/취소)을 저장하고 갱신된 추천 목록을 반환한다."""
    db.add_feedback(req.title, req.action)
    return recommend_tickets(db)


@app.post("/calendar/seed")
def seed_calendar(req: SeedRequest):
    """테스트/시연용 페르소나 과거 캘린더 이력을 DB에 역직렬화 주입한다."""
    try:
        return seed_persona(req.persona, db, analyzer)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    """탐색 중(watching)이거나 선점 대기 중(held)인 예매 작업을 즉시 취소하고 브라우저를 종료한다."""
    job, error = jobs.cancel(job_id)
    if not job and error == "작업을 찾을 수 없습니다.":
        raise HTTPException(404, error)
    if error:
        raise HTTPException(409, error)
    return {"job": job}


@app.post("/jobs/{job_id}/pay")
def pay(job_id: str):
    job, error = jobs.pay(job_id)
    if error:
        raise HTTPException(409, error)
    cond = job["condition"]
    cat_key = cond.get("category_key", "TRAIN")
    ticket = dict(TICKET_SUMMARIES.get(cat_key, TICKET_SUMMARIES["TRAIN"]))
    if cat_key == "TRAIN" and cond.get("dep_station") and cond.get("arr_station"):
        dep_t = cond.get("dep_time") or "19:30"
        ticket["head"] = f"KTX 107호 승차권 ({cond['dep_station']}→{cond['arr_station']})"
        ticket["dep"] = f"{cond['dep_station']} {dep_t}"
        ticket["arr"] = f"{cond['arr_station']}역 도착"
    if cond.get("party_size") == "1인석":
        ticket["seat"] = ticket["seat"].replace("7A·7B", "7A").replace("2매", "1매")
    elif cat_key == "TRAIN" and cond.get("travel") and cond.get("dep_time"):
        # 도착역 정보가 없어도 사용자가 고른 출발역·시각은 티켓에 반영한다.
        ticket["dep"] = f"{cond.get('dep_station') or '서울'} {cond['dep_time']}"
    travel = cond.get("travel")
    if cat_key == "TRAIN" and travel:
        dep_t = cond.get("dep_time") or ""
        ticket["travel"] = {
            **travel,
            "dep_time": dep_t,
            "explanation": (
                f"현재 위치{'(' + travel['origin_address'] + ')' if travel.get('origin_address') else ''}에서 "
                f"{travel['dep_station']}역까지 약 {travel['distance_km']}km, "
                f"이동 {travel['travel_min']}분 + 승차 준비 {travel['buffer_min']}분 + 지연 대비 여유 {travel['margin_min']}분을 "
                f"넉넉히 반영해 {dep_t} 열차로 자동 예매했어요. {travel['leave_by']}까지 출발하면 여유 있게 탈 수 있어요."
            ),
        }
    return {
        "job": job,
        "ticket": ticket,
        "calendar_event": {
            "title": f"{ticket['head']} ({ticket['seat']})",
            "start": ticket["arr"],
            "alarm_minutes_before": 120,
        },
    }
