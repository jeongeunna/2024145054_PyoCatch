"""
travel.py
사용자의 현재 위치와 출발역 사이의 거리·이동 시간을 계산하고,
이동 시간을 반영해 탈 수 있는 열차 출발 시각 후보를 만든다.

외부 지도 API 없이 동작하도록 '직선거리 x 도로 보정계수 / 구간별 평균 속도'로 추정한다.
(데모 안정성이 목적이라 키·네트워크가 필요 없다. 정확도가 필요하면 estimate_travel_minutes만 교체하면 된다.)
"""
import json
import math
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

KST = timezone(timedelta(hours=9))

# 역 이름 -> (위도, 경도). phase1/data_gen.py 의 TRAIN_STATIONS 와 동일한 17개 역.
STATION_COORDS: Dict[str, Tuple[float, float]] = {
    "서울": (37.5547, 126.9707), "수서": (37.4873, 127.1018), "용산": (37.5299, 126.9648),
    "영등포": (37.5155, 126.9076), "청량리": (37.5800, 127.0476), "광명": (37.4166, 126.8854),
    "평택": (36.9908, 127.0856), "수원": (37.2660, 126.9996), "천안": (36.8089, 127.1464),
    "천안아산": (36.7945, 127.1046), "오송": (36.6205, 127.3273), "대전": (36.3326, 127.4344),
    "동대구": (35.8795, 128.6285), "부산": (35.1150, 129.0422), "강릉": (37.7637, 128.9010),
    "전주": (35.8503, 127.1611), "익산": (35.9400, 126.9460),
}

ROAD_FACTOR = 1.3        # 직선거리 -> 실제 도로거리 보정
STATION_BUFFER_MIN = 20  # 역 도착 후 발권·승강장 이동에 필요한 여유 시간
SAFETY_MARGIN_MIN = 20   # 교통 지연 대비 추가 여유. 자동 선택 시 '넉넉하게' 잡기 위한 값
SLOT_STEP_MIN = 30       # 열차 후보 간격
MAX_OPTIONS = 4


def normalize_station(name: Optional[str]) -> Optional[str]:
    """'서울역', '서울 19:30' 같은 입력에서 등록된 역 이름만 뽑는다. 모르는 역이면 None."""
    if not name:
        return None
    # 긴 이름(천안아산)이 짧은 이름(천안)보다 먼저 매칭되도록 길이순 정렬
    for station in sorted(STATION_COORDS, key=len, reverse=True):
        if station in name:
            return station
    return None


def haversine_km(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def estimate_travel_minutes(road_km: float) -> int:
    """거리 구간별 평균 속도: 시내 25km/h, 근교 40km/h, 장거리 70km/h."""
    speed = 25.0 if road_km <= 10 else 40.0 if road_km <= 50 else 70.0
    return max(1, math.ceil(road_km / speed * 60))


def nearest_station(lat: float, lng: float) -> str:
    return min(STATION_COORDS, key=lambda s: haversine_km((lat, lng), STATION_COORDS[s]))


def _fmt(dt: datetime) -> str:
    return dt.strftime("%H:%M")


def _round_up(dt: datetime, step_min: int) -> datetime:
    dt = dt.replace(second=0, microsecond=0)
    extra = (-(dt.minute % step_min)) % step_min
    return dt + timedelta(minutes=extra)


def reverse_geocode(lat: float, lng: float, timeout_sec: float = 3.0) -> str:
    """
    좌표 -> 한글 주소. 폰 내장 지오코더가 빈 값을 줄 때를 대비한 서버 측 대체 수단이다.
    OpenStreetMap Nominatim(무료·키 불필요)을 쓰며, 네트워크 오류 등 어떤 실패든 빈 문자열을 돌려줘
    예매 흐름이 막히지 않게 한다.
    """
    url = (
        "https://nominatim.openstreetmap.org/reverse?format=jsonv2&zoom=18&accept-language=ko"
        f"&lat={lat}&lon={lng}"
    )
    # Nominatim 이용 정책상 식별 가능한 User-Agent가 필수
    req = urllib.request.Request(url, headers={"User-Agent": "PyoCatch-student-project/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as res:
            addr = json.loads(res.read().decode("utf-8")).get("address", {})
    except Exception:
        return ""
    parts = [
        addr.get("state") or addr.get("province"),
        addr.get("city") or addr.get("county"),
        addr.get("borough"),
        addr.get("suburb") or addr.get("quarter"),
        addr.get("road"),
        addr.get("house_number"),
    ]
    parts = [p for p in parts if p]
    return " ".join(p for i, p in enumerate(parts) if i == 0 or p != parts[i - 1])


def build_travel_plan(
    lat: float,
    lng: float,
    dep_station: Optional[str] = None,
    desired_time: Optional[str] = None,
    event_start: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """현재 위치 -> 출발역 이동 시간과 선택 가능한 열차 출발 시각 목록을 반환한다."""
    now = now or datetime.now(KST)

    station = normalize_station(dep_station)
    station_guessed = station is None
    if station_guessed:
        # 출발역을 알 수 없으면 사용자와 가장 가까운 역을 출발역으로 제안한다.
        station = nearest_station(lat, lng)

    straight_km = haversine_km((lat, lng), STATION_COORDS[station])
    road_km = straight_km * ROAD_FACTOR
    travel_min = estimate_travel_minutes(road_km)
    need_min = travel_min + STATION_BUFFER_MIN + SAFETY_MARGIN_MIN

    # 일정이 오늘이면 '지금 출발' 기준, 다른 날이면 그날 이른 아침부터 선택 가능
    base_day = now
    if event_start:
        try:
            parsed = datetime.fromisoformat(event_start.replace("Z", "+00:00")).astimezone(KST)
            if parsed.date() != now.date():
                base_day = parsed.replace(hour=6, minute=0, second=0, microsecond=0)
        except ValueError:
            pass  # 시각 파싱 실패 시 '지금' 기준으로 진행
    earliest = _round_up(base_day + timedelta(minutes=need_min), SLOT_STEP_MIN)

    times: List[datetime] = []
    desired_dt: Optional[datetime] = None
    if desired_time:
        try:
            hh, mm = map(int, desired_time.split(":"))
            desired_dt = base_day.replace(hour=hh, minute=mm, second=0, microsecond=0)
        except ValueError:
            desired_dt = None
    if desired_dt and desired_dt >= earliest:
        times.append(desired_dt)
    slot = earliest
    while len(times) < MAX_OPTIONS:
        if slot not in times:
            times.append(slot)
        slot += timedelta(minutes=SLOT_STEP_MIN)
    times.sort()

    # 원하던 시각이 가능하면 그것을 추천하고, 아니면 가장 빠른 탑승 가능 시각을 추천한다.
    has_desired = any(bool(desired_dt and t == desired_dt) for t in times[:MAX_OPTIONS])
    options = []
    for idx, t in enumerate(times[:MAX_OPTIONS]):
        is_desired = bool(desired_dt and t == desired_dt)
        options.append({
            "time": _fmt(t),
            "leave_by": _fmt(t - timedelta(minutes=need_min)),
            "is_desired": is_desired,
            "recommended": is_desired if has_desired else idx == 0,
        })

    return {
        "dep_station": station,
        "station_guessed": station_guessed,
        "distance_km": round(straight_km, 1),
        "road_km": round(road_km, 1),
        "travel_min": travel_min,
        "buffer_min": STATION_BUFFER_MIN,
        "margin_min": SAFETY_MARGIN_MIN,
        "desired_missed": bool(desired_dt and desired_dt < earliest),
        "options": options,
    }
