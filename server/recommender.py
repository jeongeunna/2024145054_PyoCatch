"""
recommender.py
로컬 SQLite DB에 축적된 과거 취미 프로필과 미래 일정의 공백 시간(Free-Slot)을 결합하여
사용자에게 가장 알맞은 티켓을 능동적으로 추천(Proactive Recommendation)하는 엔진.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from db import CalendarDB

KST = timezone(timedelta(hours=9))

CATEGORY_NAMES = {
    "TRAIN": "기차(KTX)",
    "BASEBALL": "야구/스포츠",
    "CONCERT": "콘서트/페스티벌",
    "MUSICAL": "뮤지컬/연극",
    "POPUP": "전시/팝업스토어",
    "CAMPING": "캠핑/글램핑",
}

# 카테고리별 추천 가능한 대표 티켓 카탈로그 (시작 시각, 소요 시간, 장소)
TICKET_CATALOG: Dict[str, List[Dict[str, Any]]] = {
    "BASEBALL": [
        {"title": "프로야구 잠실 더비 (두산 vs LG)", "location": "잠실야구장", "hour": 18, "minute": 30, "duration_h": 3.5, "weekend_only": False},
        {"title": "고척 스카이돔 주말 야구 직관", "location": "고척스카이돔", "hour": 14, "minute": 0, "duration_h": 3.5, "weekend_only": True},
        {"title": "인천 문학 야구장 저녁 경기", "location": "인천SSG랜더스필드", "hour": 18, "minute": 30, "duration_h": 3.5, "weekend_only": False},
        {"title": "수원 KT위즈파크 프로야구 직관", "location": "수원KT위즈파크", "hour": 18, "minute": 30, "duration_h": 3.5, "weekend_only": False},
    ],
    "CONCERT": [
        {"title": "주말 라이브 아레나 콘서트", "location": "올림픽체조경기장 KSPO DOME", "hour": 18, "minute": 0, "duration_h": 3.0, "weekend_only": True},
        {"title": "퇴근 후 어쿠스틱 라이브 공연", "location": "예스24 라이브홀", "hour": 19, "minute": 30, "duration_h": 2.5, "weekend_only": False},
        {"title": "밴드 단독 스탠딩 콘서트", "location": "잠실실내체육관", "hour": 18, "minute": 30, "duration_h": 3.0, "weekend_only": False},
    ],
    "MUSICAL": [
        {"title": "대극장 뮤지컬 VIP 관람", "location": "샤롯데씨어터", "hour": 19, "minute": 0, "duration_h": 3.0, "weekend_only": False},
        {"title": "주말 마티네 뮤지컬 공연", "location": "블루스퀘어 신한카드홀", "hour": 14, "minute": 0, "duration_h": 3.0, "weekend_only": True},
        {"title": "오페라극장 갈라 콘서트", "location": "예술의전당 오페라극장", "hour": 19, "minute": 30, "duration_h": 2.5, "weekend_only": False},
    ],
    "TRAIN": [
        {"title": "강릉 바다 힐링 KTX 당일치기", "location": "서울역", "hour": 9, "minute": 0, "duration_h": 6.0, "weekend_only": True},
        {"title": "부산행 KTX 주말 특가 열차", "location": "서울역", "hour": 18, "minute": 30, "duration_h": 3.0, "weekend_only": False},
    ],
    "POPUP": [
        {"title": "성수동 인기 캐릭터 팝업스토어", "location": "성수동 스페이스", "hour": 14, "minute": 0, "duration_h": 2.0, "weekend_only": False},
        {"title": "더현대 서울 특별 전시 사전예약", "location": "더현대 서울", "hour": 15, "minute": 0, "duration_h": 2.0, "weekend_only": True},
    ],
    "CAMPING": [
        {"title": "가평 숲속 프리미엄 글램핑", "location": "가평 자연휴양림", "hour": 15, "minute": 0, "duration_h": 6.0, "weekend_only": True},
    ],
}

WEEKDAY_NAMES = ["월", "화", "수", "목", "금", "토", "일"]


def _parse_dt(iso_str: str) -> Optional[datetime]:
    """ISO 문자열을 KST 기준 datetime으로 안전하게 변환한다."""
    if not iso_str:
        return None
    try:
        clean = iso_str.replace("Z", "+00:00")
        dt = datetime.fromisoformat(clean)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=KST)
        return dt.astimezone(KST)
    except ValueError:
        return None


def _has_conflict(
    slot_start: datetime,
    slot_end: datetime,
    busy_intervals: List[Tuple[datetime, datetime]],
) -> bool:
    """제안하려는 시간대가 기존 캘린더 일정과 겹치는지 검사한다."""
    for b_start, b_end in busy_intervals:
        if slot_start < b_end and slot_end > b_start:
            return True
    return False


def find_free_slots(db: CalendarDB, days_ahead: int = 14) -> List[Dict[str, Any]]:
    """
    내일부터 향후 days_ahead일 동안, 여가 활동이 가능한 '비어 있는 시간대'를 탐색한다.
    - 평일: 18:30 ~ 22:30
    - 주말: 14:00 ~ 22:00
    """
    now = datetime.now(KST)
    start_window = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    end_window = start_window + timedelta(days=days_ahead)

    events = db.get_events(
        start_after=start_window.isoformat(),
        end_before=end_window.isoformat(),
    )

    busy_intervals: List[Tuple[datetime, datetime]] = []
    for ev in events:
        if ev.get("all_day"):
            continue
        s = _parse_dt(ev["start_time"])
        e = _parse_dt(ev["end_time"])
        if s and e:
            busy_intervals.append((s, e))

    free_slots: List[Dict[str, Any]] = []
    for offset in range(days_ahead):
        day = start_window + timedelta(days=offset)
        is_weekend = day.weekday() >= 5

        if is_weekend:
            candidates = [
                (day.replace(hour=14, minute=0), day.replace(hour=18, minute=0)),
                (day.replace(hour=18, minute=0), day.replace(hour=22, minute=0)),
            ]
        else:
            candidates = [
                (day.replace(hour=18, minute=30), day.replace(hour=22, minute=30)),
            ]

        for c_start, c_end in candidates:
            if not _has_conflict(c_start, c_end, busy_intervals):
                free_slots.append({
                    "date": day.strftime("%Y-%m-%d"),
                    "weekday": WEEKDAY_NAMES[day.weekday()],
                    "is_weekend": is_weekend,
                    "start": c_start,
                    "end": c_end,
                    "label": f"{day.month}/{day.day} ({WEEKDAY_NAMES[day.weekday()]}) {c_start.strftime('%H:%M')}~{c_end.strftime('%H:%M')}",
                })

    return free_slots


def _infer_preferred_party_size(db: CalendarDB, category_key: str) -> str:
    """과거 해당 카테고리 일정의 동반 인원 비율을 보고 1인/다인 여부를 추론한다."""
    events = db.get_events()
    cat_events = [e for e in events if e.get("category_key") == category_key]
    if not cat_events:
        return "2인 이상 연석"
    multi_cnt = sum(1 for e in cat_events if e.get("party_size") != "1인석")
    return "2인 이상 연석" if multi_cnt >= len(cat_events) / 2 else "1인석"


def recommend_tickets(db: CalendarDB, top_k: int = 3, days_ahead: int = 14) -> Dict[str, Any]:
    """
    1. user_profile에서 사용자의 취미 선호도 순위를 읽고
    2. 미래 캘린더의 빈 시간(Free-Slot)과 교차 매칭하여
    3. 가장 적합한 추천 티켓 목록을 생성한다.
    """
    profile = db.get_user_profile()
    if not profile:
        return {
            "has_profile": False,
            "profile": [],
            "recommendations": [],
            "message": "아직 분석된 과거 취미 이력이 없습니다. 일정을 동기화하거나 테스트 이력을 추가해 보세요.",
        }

    free_slots = find_free_slots(db, days_ahead=days_ahead)
    if not free_slots:
        return {
            "has_profile": True,
            "profile": profile,
            "recommendations": [],
            "message": "향후 2주간 비어 있는 여가 시간대가 없습니다.",
        }

    now_iso = datetime.now(KST).isoformat()
    upcoming_titles = {e["title"] for e in db.get_events(start_after=now_iso)}

    def _pick(excluded_set: set, limit: int) -> List[Dict[str, Any]]:
        picked: List[Dict[str, Any]] = []
        used_dates = set()

        for pref in profile:
            cat_key = pref["category_key"]
            score = pref["preference_score"]
            catalog = TICKET_CATALOG.get(cat_key, [])
            if not catalog:
                continue

            party_size = _infer_preferred_party_size(db, cat_key)
            cat_name = CATEGORY_NAMES.get(cat_key, cat_key)

            for ticket in catalog:
                if ticket["title"] in upcoming_titles or ticket["title"] in excluded_set:
                    continue

                # 티켓 시간과 겹치지 않고 조건(주말 전용 여부)이 맞는 가장 가까운 빈 시간 슬롯 찾기
                for slot in free_slots:
                    if slot["date"] in used_dates:
                        continue
                    if ticket["weekend_only"] and not slot["is_weekend"]:
                        continue

                    t_start = slot["start"].replace(hour=ticket["hour"], minute=ticket["minute"])
                    t_end = t_start + timedelta(hours=ticket["duration_h"])

                    # 빈 시간 슬롯 내에 티켓 일정이 수용 가능한지 확인 (오차 1시간 여유)
                    if t_start >= slot["start"] - timedelta(hours=1) and t_end <= slot["end"] + timedelta(hours=1):
                        pct = round(score * 100)
                        picked.append({
                            "title": ticket["title"],
                            "category_key": cat_key,
                            "category_name": cat_name,
                            "location": ticket["location"],
                            "party_size": party_size,
                            "start_time": t_start.isoformat(),
                            "end_time": t_end.isoformat(),
                            "date_label": f"{t_start.month}/{t_start.day} ({slot['weekday']}) {t_start.strftime('%H:%M')}",
                            "free_slot_label": slot["label"],
                            "match_score": score,
                            "reason": f"최근 '{cat_name}' 관심도 {pct}% · {slot['label']} 일정 비어 있음",
                        })
                        used_dates.add(slot["date"])
                        break

                if len(picked) >= limit:
                    break
            if len(picked) >= limit:
                break
        return picked

    # 1차: 사용자가 싫다/취소 피드백한 티켓을 제외하고 우선 추천
    excluded_titles = db.get_excluded_titles()
    recommendations = _pick(excluded_titles, top_k)

    # 2차(최소 1회 추천 보장): 모든 후보가 제외되어 빈 시간대에 추천이 0건이면 피드백 주기를 초기화하고 순환 추천
    if not recommendations and excluded_titles:
        db.clear_feedback()
        recommendations = _pick(set(), top_k)

    return {
        "has_profile": True,
        "profile": profile,
        "free_slot_count": len(free_slots),
        "recommendations": recommendations,
    }
