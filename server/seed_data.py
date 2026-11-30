"""
seed_data.py
테스트 및 시연용 가상 캘린더 이력 역직렬화(Deserialization) 주입기.
과거 60일 치 일정을 수동 입력할 필요 없이 페르소나별 가상 일정을 날짜 역산 후
Phase 1 Char-CNN으로 분석하여 로컬 SQLite DB(pyocatch.db)에 적재한다.

실행: python seed_data.py --persona baseball_fan
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "phase1"))

from calendar_ai import CalendarAnalyzer  # noqa: E402
from db import CalendarDB  # noqa: E402
from recommender import recommend_tickets  # noqa: E402

KST = timezone(timedelta(hours=9))

# 페르소나별 직렬화된 가상 일정 템플릿
PERSONAS: Dict[str, List[Dict[str, Any]]] = {
    "baseball_fan": [
        {"title": "두산 vs LG 잠실 더비 직관", "location": "잠실야구장", "memo": "민수랑 같이 2매", "days_offset": -45, "hour": 18, "minute": 30, "duration_h": 3.5},
        {"title": "친구와 고척 스카이돔 야구 관람", "location": "고척스카이돔", "memo": "연석 예매", "days_offset": -31, "hour": 14, "minute": 0, "duration_h": 3.5},
        {"title": "잠실 야구장 테이블석 응원", "location": "잠실야구장", "memo": "2명 함께", "days_offset": -18, "hour": 18, "minute": 30, "duration_h": 3.5},
        {"title": "아이유 단독 콘서트 관람", "location": "올림픽체조경기장 KSPO DOME", "memo": "친구와 2매", "days_offset": -11, "hour": 18, "minute": 0, "duration_h": 3.0},
        {"title": "팀 주간 정기 회의", "location": "회사 대회의실", "memo": "필수 참석", "days_offset": -7, "hour": 10, "minute": 0, "duration_h": 1.5},
        {"title": "프로야구 포스트시즌 직관", "location": "잠실야구장", "memo": "연석 예약", "days_offset": -4, "hour": 18, "minute": 30, "duration_h": 3.5},
        {"title": "치과 정기 스케일링", "location": "강남 세브란스", "memo": "혼자 방문", "days_offset": 2, "hour": 19, "minute": 0, "duration_h": 1.5},
    ],
    "musical_fan": [
        {"title": "오페라의 유령 뮤지컬 관람", "location": "샤롯데씨어터", "memo": "여친이랑 2매", "days_offset": -40, "hour": 19, "minute": 0, "duration_h": 3.0},
        {"title": "지킬앤하이드 뮤지컬 데이트", "location": "블루스퀘어 신한카드홀", "memo": "2명 함께", "days_offset": -25, "hour": 19, "minute": 0, "duration_h": 3.0},
        {"title": "성수동 캐릭터 팝업스토어", "location": "성수동 스페이스", "memo": "같이 가기로 함", "days_offset": -14, "hour": 14, "minute": 0, "duration_h": 2.0},
        {"title": "킹키부츠 대극장 뮤지컬", "location": "샤롯데씨어터", "memo": "연석 예매", "days_offset": -6, "hour": 19, "minute": 0, "duration_h": 3.0},
        {"title": "전공 과제 발표 평가", "location": "학생회관 301호", "memo": "시간 엄수", "days_offset": 3, "hour": 14, "minute": 0, "duration_h": 2.0},
    ],
    "traveler": [
        {"title": "강릉 당일치기 KTX 여행", "location": "서울역", "memo": "친구와 함께 2매", "days_offset": -38, "hour": 9, "minute": 0, "duration_h": 6.0},
        {"title": "가평 숲속 글램핑 1박", "location": "가평 자연휴양림", "memo": "가족과 함께", "days_offset": -20, "hour": 15, "minute": 0, "duration_h": 6.0},
        {"title": "여수 밤바다 KTX 기차여행", "location": "용산역", "memo": "2명 연석", "days_offset": -9, "hour": 8, "minute": 30, "duration_h": 6.0},
        {"title": "팀 프로젝트 마감 회의", "location": "회사 대회의실", "memo": "필수 참석", "days_offset": 1, "hour": 19, "minute": 0, "duration_h": 2.0},
    ],
}


def seed_persona(
    persona: str,
    db: CalendarDB,
    analyzer: CalendarAnalyzer,
) -> Dict[str, Any]:
    """선택된 페르소나의 가상 일정을 오늘 날짜 기준으로 역직렬화하여 DB에 적재한다."""
    if persona not in PERSONAS:
        raise ValueError(f"지원하지 않는 페르소나입니다: {persona} (가능: {list(PERSONAS.keys())})")

    # 이전 테스트용 가상 데이터만 깔끔히 비우고 새로 주입한다.
    db.clear_seed_events()

    now = datetime.now(KST)
    template_list = PERSONAS[persona]

    raw_events = [(ev["title"], ev["memo"], ev["location"]) for ev in template_list]
    analyzed_list = analyzer.analyze_many(raw_events)

    to_upsert = []
    for idx, (tpl, res) in enumerate(zip(template_list, analyzed_list)):
        target_day = (now + timedelta(days=tpl["days_offset"])).replace(
            hour=tpl["hour"], minute=tpl["minute"], second=0, microsecond=0
        )
        end_day = target_day + timedelta(hours=tpl["duration_h"])

        is_hobby = 1 if (res["category_key"] != "GENERAL" or res.get("is_leisure")) else 0

        to_upsert.append({
            "id": f"seed_{persona}_{idx}",
            "title": tpl["title"],
            "location": tpl["location"],
            "memo": tpl["memo"],
            "start_time": target_day.isoformat(),
            "end_time": end_day.isoformat(),
            "all_day": False,
            "category_key": res["category_key"],
            "category_name": res["category_name"],
            "is_hobby": is_hobby,
            "party_size": res["party_size"],
            "can_swap": res["can_swap"],
        })

    sync_stats = db.upsert_events(to_upsert)
    rec = recommend_tickets(db)
    return {
        "persona": persona,
        "sync_stats": sync_stats,
        "recommendation_result": rec,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--persona", choices=list(PERSONAS.keys()), default="baseball_fan")
    args = parser.parse_args()

    db = CalendarDB()
    analyzer = CalendarAnalyzer()
    result = seed_persona(args.persona, db, analyzer)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
