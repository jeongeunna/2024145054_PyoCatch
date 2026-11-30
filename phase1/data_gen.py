"""
data_gen.py
캘린더 일정 문장 대용량 데이터셋 생성기 (Phase 1 대규모 고도화 버전).
총 7개 카테고리(기차, 야구/스포츠, 콘서트, 뮤지컬, 팝업/전시, 캠핑, 일반 고정)에 대해
실제 인기 아티스트, 프로야구/축구/e스포츠 전 구단, 대극장 뮤지컬, 전국 기차역,
장소(Location, @ 위치), 이모지, 캘린더 줄임말을 대폭 확충하여 12,000건을 생성한다.

라벨 4종:
- category: 0=기차, 1=야구/스포츠, 2=콘서트, 3=뮤지컬, 4=팝업/전시, 5=캠핑, 6=일반/일상
- kind    : 0=바쁜 고정 일정(busy), 1=여가/취미 일정(leisure)
- pax     : 0=1인석, 1=2인 이상 연석
- flex    : 0=변경 불가, 1=스케줄 스왑 가능
"""
import csv
import random
from pathlib import Path

random.seed(42)

# (활동 문구, category, kind, flex, pax_mode)
# pax_mode: "solo_only" = 항상 1인(출장·진료·시험 등), "both" = 1인/동반 모두 가능
CATEGORY_ACTIVITIES = [
    # 0: TRAIN (철도/KTX/SRT/ITX)
    ("부산 출장 KTX", 0, 0, 0, "solo_only"),
    ("대전 본사 출장 ITX", 0, 0, 0, "solo_only"),
    ("수서역 SRT 출장", 0, 0, 0, "solo_only"),
    ("새벽 기차 서울역 출장", 0, 0, 0, "solo_only"),
    ("오송 연구단지 출장 KTX", 0, 0, 0, "solo_only"),
    ("대구 지사 미팅 열차", 0, 0, 0, "solo_only"),
    ("본가 내려가는 기차", 0, 1, 1, "both"),
    ("강릉 여행 KTX 산천", 0, 1, 1, "both"),
    ("동대구행 열차 예매", 0, 1, 1, "both"),
    ("주말 광주송정 기차표", 0, 1, 1, "both"),
    ("퇴근 후 KTX 부산행", 0, 1, 1, "both"),
    ("수서 SRT 부산 여행", 0, 1, 1, "both"),
    ("ITX 청춘 춘천 나들이", 0, 1, 1, "both"),
    ("여수 당일치기 KTX 여행", 0, 1, 1, "both"),
    ("전주 한옥마을 무궁화호", 0, 1, 1, "both"),
    ("포항 바다열차 기차여행", 0, 1, 1, "both"),
    ("신경주행 주말 열차", 0, 1, 1, "both"),
    ("목포행 호남선 KTX", 0, 1, 1, "both"),
    ("명절 귀성길 KTX 승차권", 0, 1, 0, "both"),
    ("추석 연휴 SRT 예매", 0, 1, 0, "both"),

    # 1: BASEBALL & SPORTS (프로야구, 축구 A매치, e스포츠)
    ("잠실 야구장 직관", 1, 1, 1, "both"),
    ("문학 경기장 원정 응원", 1, 1, 1, "both"),
    ("프로야구 개막전 직관", 1, 1, 1, "both"),
    ("두산 vs LG 잠실 더비", 1, 1, 1, "both"),
    ("수원 kt위즈파크 야구", 1, 1, 1, "both"),
    ("고척스카이돔 야구 직관", 1, 1, 1, "both"),
    ("KIA 타이거즈 원정 경기", 1, 1, 1, "both"),
    ("롯데 사직야구장 응원", 1, 1, 1, "both"),
    ("삼성 라이온즈 파크 직관", 1, 1, 1, "both"),
    ("한화 이글스 대전 홈경기", 1, 1, 1, "both"),
    ("SSG 랜더스필드 야구 예매", 1, 1, 1, "both"),
    ("창원 NC파크 야구 관람", 1, 1, 1, "both"),
    ("테이블석 야구 직관 예매", 1, 1, 1, "both"),
    ("프로야구 포스트시즌 코시 예매", 1, 1, 1, "both"),
    ("축구 국가대표 A매치 직관", 1, 1, 1, "both"),
    ("K리그 주말 경기 예매", 1, 1, 1, "both"),
    ("LCK 롤 결승전 직관 티켓팅", 1, 1, 1, "both"),
    ("롤드컵 경기 직관 티켓", 1, 1, 1, "both"),
    ("프로농구 챔프전 경기 관람", 1, 1, 1, "both"),

    # 2: CONCERT (아이돌, 밴드, 대형 페스티벌, 내한)
    ("아이유 단독 콘서트", 2, 1, 1, "both"),
    ("임영웅 콘서트 티켓팅", 2, 1, 1, "both"),
    ("데이식스 DAY6 콘서트", 2, 1, 1, "both"),
    ("세븐틴 월드투어 콘서트", 2, 1, 1, "both"),
    ("뉴진스 팬미팅 티켓", 2, 1, 1, "both"),
    ("에스파 단독 콘서트 관람", 2, 1, 1, "both"),
    ("방탄소년단 BTS 라이브", 2, 1, 1, "both"),
    ("싸이 흠뻑쇼 티켓팅", 2, 1, 1, "both"),
    ("성시경 축가 콘서트", 2, 1, 1, "both"),
    ("넬 단독 클럽 콘서트", 2, 1, 1, "both"),
    ("찰리 푸스 내한 콘서트", 2, 1, 1, "both"),
    ("콜드플레이 내한 라이브", 2, 1, 1, "both"),
    ("서울재즈페스티벌 서재페", 2, 1, 1, "both"),
    ("펜타포트 락페스티벌", 2, 1, 1, "both"),
    ("워터밤 페스티벌 예매", 2, 1, 1, "both"),
    ("연말 힙합 페스티벌", 2, 1, 1, "both"),
    ("체조경기장 라이브 콘서트", 2, 1, 1, "both"),
    ("고척돔 스탠딩 콘서트", 2, 1, 1, "both"),
    ("아티스트 공식 팬미팅", 2, 1, 1, "both"),
    ("오케스트라 정기 연주회", 2, 1, 1, "both"),

    # 3: MUSICAL & THEATER (대극장 뮤지컬, 대학로 연극)
    ("샤롯데 오페라의 유령 뮤지컬", 3, 1, 1, "both"),
    ("킹키부츠 뮤지컬 관람", 3, 1, 1, "both"),
    ("레미제라블 대극장 뮤지컬", 3, 1, 1, "both"),
    ("지킬앤하이드 뮤지컬 예매", 3, 1, 1, "both"),
    ("헤드윅 뮤지컬 티켓팅", 3, 1, 1, "both"),
    ("맘마미아 뮤지컬 관람", 3, 1, 1, "both"),
    ("시카고 내한 뮤지컬", 3, 1, 1, "both"),
    ("몬테크리스토 뮤지컬", 3, 1, 1, "both"),
    ("프랑켄슈타인 뮤지컬 관람", 3, 1, 1, "both"),
    ("드라큘라 뮤지컬 1층 예매", 3, 1, 1, "both"),
    ("블루스퀘어 대극장 공연", 3, 1, 1, "both"),
    ("예술의전당 오페라 관람", 3, 1, 1, "both"),
    ("충무아트센터 뮤지컬", 3, 1, 1, "both"),
    ("디큐브아트센터 공연", 3, 1, 1, "both"),
    ("대학로 옥탑방고양이 연극", 3, 1, 1, "both"),
    ("대학로 쉬어매드니스 연극", 3, 1, 1, "both"),
    ("대학로 로코 연극 관람", 3, 1, 1, "both"),
    ("대학로 소극장 코미디 연극", 3, 1, 1, "both"),

    # 4: POPUP & EXHIBITION (팝업스토어, 미술관, 기획전)
    ("성수동 캐릭터 팝업스토어", 4, 1, 1, "both"),
    ("더현대 서울 팝업 사전예약", 4, 1, 1, "both"),
    ("코엑스 일러스트페어 티켓", 4, 1, 1, "both"),
    ("DDP 특별 디자인 기획전", 4, 1, 1, "both"),
    ("국립현대미술관 특별전", 4, 1, 1, "both"),
    ("리움미술관 고미술 기획전", 4, 1, 1, "both"),
    ("디즈니 100주년 팝업스토어", 4, 1, 1, "both"),
    ("짱구는 못말려 팝업 예약", 4, 1, 1, "both"),
    ("지브리 스튜디오 애니메이션전", 4, 1, 1, "both"),
    ("원피스 대해적시대 전시회", 4, 1, 1, "both"),
    ("성수 굿즈 팝업 오픈런", 4, 1, 1, "both"),
    ("서촌 흑백 사진전 관람", 4, 1, 1, "both"),
    ("한남동 현대 갤러리 기획전", 4, 1, 1, "both"),
    ("인사동 미디어아트 전시", 4, 1, 1, "both"),

    # 5: CAMPING & GLAMPING (캠핑, 글램핑, 차박, 휴양림)
    ("가평 별빛 글램핑 예약", 5, 1, 1, "both"),
    ("포천 숲속 오토캠핑장", 5, 1, 1, "both"),
    ("태안 몽산포 오토캠핑장", 5, 1, 1, "both"),
    ("강원도 영월 노지 차박 캠핑", 5, 1, 1, "both"),
    ("국립공원 야영장 텐트 캠핑", 5, 1, 1, "both"),
    ("자연휴양림 숲속의집 예약", 5, 1, 1, "both"),
    ("계곡 프리미엄 글램핑 1박", 5, 1, 1, "both"),
    ("양평 감성 카라반 캠핑", 5, 1, 1, "both"),
    ("춘천 호수 글램핑 예약", 5, 1, 1, "both"),
    ("지리산 달궁 야영장 캠핑", 5, 1, 1, "both"),
    ("안면도 바다 캠핑장", 5, 1, 1, "both"),
    ("홍천 럭셔리 글램핑 1박2일", 5, 1, 1, "both"),
    ("평창 마운틴 펜션 예약", 5, 1, 1, "both"),
    ("강릉 오션뷰 풀빌라 숙소", 5, 1, 1, "both"),
    ("가평 독채 스파 펜션 1박", 5, 1, 1, "both"),
    ("속초 리조트 가족 숙소 예약", 5, 1, 1, "both"),
    ("경주 한옥 독채 숙소 예약", 5, 1, 1, "both"),
    ("주말 호캉스 호텔 숙박", 5, 1, 1, "both"),
    ("여수 바다 앞 펜션 예매", 5, 1, 1, "both"),
    ("양양 감성 에어비앤비 숙소", 5, 1, 1, "both"),

    # 6: GENERAL (일반 업무/학교 고정 일정 + 일상/병원)
    ("팀 주간 정기 회의", 6, 0, 0, "solo_only"),
    ("오전 개발 스탠드업 미팅", 6, 0, 0, "solo_only"),
    ("전공 중간고사 시험", 6, 0, 0, "solo_only"),
    ("전공 기말고사 시험", 6, 0, 0, "solo_only"),
    ("전공 과제 발표 평가", 6, 0, 0, "solo_only"),
    ("토익 정기 시험", 6, 0, 0, "solo_only"),
    ("자격증 필기 시험 응시", 6, 0, 0, "solo_only"),
    ("하반기 대기업 최종 면접", 6, 0, 0, "solo_only"),
    ("면접 스터디 모의 면접", 6, 0, 0, "solo_only"),
    ("치과 스케일링 예약", 6, 0, 0, "solo_only"),
    ("치과 임플란트 수술 진료", 6, 0, 0, "solo_only"),
    ("사랑니 발치 예약 진료", 6, 0, 0, "solo_only"),
    ("정형외과 도수 물리치료", 6, 0, 0, "solo_only"),
    ("피부과 레이저 병원 진료", 6, 0, 0, "solo_only"),
    ("종합 건강검진 예약", 6, 0, 0, "solo_only"),
    ("안과 라식 정기 검진", 6, 0, 0, "solo_only"),
    ("회사 정규 출근", 6, 0, 0, "solo_only"),
    ("졸업작품 지도교수 미팅", 6, 0, 0, "solo_only"),
    ("동사무소 주민센터 서류 발급", 6, 0, 0, "solo_only"),
    ("자동차 정기 종합 검사", 6, 0, 0, "solo_only"),
    ("개인 헬스장 1:1 PT", 6, 0, 1, "solo_only"),
    ("기구 필라테스 개인 레슨", 6, 0, 1, "solo_only"),
    ("카페에서 자격증 공부", 6, 0, 1, "solo_only"),
    ("도서관 전공 서적 독서", 6, 0, 1, "solo_only"),
    ("혼밥 점심 식사", 6, 1, 1, "solo_only"),
    ("집에서 휴식 및 낮잠", 6, 1, 1, "solo_only"),
    ("미용실 염색 커트 예약", 6, 0, 1, "solo_only"),
    ("동네 산책 및 조깅", 6, 1, 1, "both"),
    ("동네 맛집 저녁 식사", 6, 1, 1, "both"),
    ("주말 독서 모임 참여", 6, 1, 1, "both"),
]

# 카테고리별 대표 장소 풀 (캘린더의 location 필드, @ 장소 형태로 결합)
CATEGORY_LOCATIONS = {
    0: ["서울역", "용산역", "수서역", "부산역", "동대구역", "대전역", "강릉역", "전주역", "광주송정역", "포항역"],
    1: ["잠실야구장", "고척스카이돔", "인천SSG랜더스필드", "수원KT위즈파크", "사직야구장", "대구삼성라이온즈파크", "광주기아챔피언스필드", "상암월드컵경기장", "롤파크"],
    2: ["올림픽체조경기장 KSPO DOME", "잠실실내체육관", "고척스카이돔", "상암월드컵경기장", "올림픽공원 잔디마당", "핸드볼경기장", "KBS홀"],
    3: ["샤롯데씨어터", "블루스퀘어 신한카드홀", "예술의전당 오페라극장", "충무아트센터 대극장", "디큐브링크아트센터", "대학로 드림아트센터", "대학로 틴틴홀"],
    4: ["성수동 스페이스", "더현대 서울 지하2층", "코엑스 A홀", "DDP 배움터", "국립현대미술관 서울관", "리움미술관", "세종문화회관 미술관"],
    5: ["가평 자연휴양림", "포천 산정호수 글램핑", "태안 몽산포 캠핑장", "강원도 영월 계곡", "지리산 국립공원 야영장", "양평 용문산 글램핑", "평창 알펜시아 리조트", "강릉 스파 펜션", "속초 오션뷰 숙소"],
    6: ["회사 대회의실", "학생회관 301호", "강남 세브란스병원", "연세치과", "서울안과", "스타벅스", "구립도서관", "집"],
}

# 1인(solo) / 다인(multi) / 고정(fixed) 표현
SOLO_PREFIX = ["혼자", "혼자서", "나홀로", "나혼자", "개인적으로", "1인", "단독", "", ""]
MULTI_PREFIX = [
    "민수랑", "지수랑", "친구와", "친구들이랑", "여친이랑", "남친이랑",
    "여자친구와", "남자친구랑", "엄마랑", "아빠랑", "부모님과", "가족과",
    "가족이랑", "동생이랑", "언니랑", "형이랑", "동기들이랑", "선배랑",
    "룸메이트와", "짝꿍이랑", "우리끼리", "둘이서", "셋이서", "와이프랑", "남편이랑", "",
]

SOLO_MEMO = [
    "", "", "혼자 다녀옴", "개인 시간", "혼자 예매", "1인 관람",
    "1매만 예매", "나혼자 감", "혼밥하고 귀가", "조용히 혼자", "연차 쓰고 혼자",
]
FIXED_MEMO = [
    "", "", "변경 불가", "필수 참석", "시간 엄수", "10분 전 도착",
    "혼자 방문", "일정 고정", "개인 사유 변경 안 됨", "지각 금지", "신분증 지참",
]
MULTI_MEMO = [
    "", "데이트", "주말 데이트", "기념일 데이트", "소개팅", "여친이랑",
    "엄마랑 같이", "같이 가기로 함", "함께 관람", "일행 있음",
    "2명 함께", "두명 예매", "연석 예약 필요", "나란히 앉기", "커플석",
    "2매 예매", "친구랑 더블예약", "모임", "가족 나들이",
]

SOLO_TAGS = ["", "", "(혼자)", "(1인)", "1매"]
MULTI_TAGS = ["", "", "(2명)", "(둘이서)", "2매", "연석", "w/ 친구", "w/ 여친"]

TIMES = [
    "월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일",
    "토욜", "금욜", "내일", "오늘", "이번 주말", "다음주", "",
]
SLOTS = [
    "아침", "오전", "점심", "오후", "저녁", "밤",
    "10시", "11시", "오후 2시", "2시", "3시", "오후 4시", "14:00", "18:30", "19:30", "오후 7시", "",
]
COLLOQUIAL_TIMES = [
    "18시에", "19시에", "14시에", "오후 6시에", "오후 7시에", "토요일 저녁에", "금요일 밤에", "내일 아침에", "주말에", "",
]
TRAIN_STATIONS = [
    "서울역", "수서역", "용산역", "영등포역", "청량리역", "광명역", "평택역", "수원역",
    "천안역", "천안아산역", "오송역", "대전역", "동대구역", "부산역", "강릉역", "전주역", "익산역",
]
# [풀 1] 카테고리 분류 핵심 단어/구문 + [풀 2] 구어체 어미 (직교 조합용)
COLLOQUIAL_CORES = [
    # 0: TRAIN
    ("기차표", 0, 1, 1, "both"),
    ("KTX 기차", 0, 1, 1, "both"),
    ("SRT 열차", 0, 1, 1, "both"),
    ("무궁화호 기차", 0, 1, 1, "both"),
    # 1: BASEBALL
    ("잠실에서 야구 직관", 1, 1, 1, "both"),
    ("고척돔 야구 경기", 1, 1, 1, "both"),
    ("프로야구 경기", 1, 1, 1, "both"),
    ("축구 A매치 직관", 1, 1, 1, "both"),
    ("롤파크 LCK 직관", 1, 1, 1, "both"),
    # 2: CONCERT
    ("아이유 콘서트", 2, 1, 1, "both"),
    ("임영웅 콘서트", 2, 1, 1, "both"),
    ("밴드 라이브 공연", 2, 1, 1, "both"),
    ("페스티벌 콘서트", 2, 1, 1, "both"),
    # 3: MUSICAL
    ("샤롯데에서 뮤지컬", 3, 1, 1, "both"),
    ("블루스퀘어 뮤지컬", 3, 1, 1, "both"),
    ("대학로 연극", 3, 1, 1, "both"),
    ("대극장 뮤지컬", 3, 1, 1, "both"),
    # 4: POPUP
    ("성수동 팝업스토어", 4, 1, 1, "both"),
    ("더현대 팝업 전시", 4, 1, 1, "both"),
    ("미술관 특별 전시회", 4, 1, 1, "both"),
    # 5: CAMPING & STAY
    ("가평으로 글램핑", 5, 1, 1, "both"),
    ("평창에서 펜션", 5, 1, 1, "both"),
    ("강원도 독채 펜션", 5, 1, 1, "both"),
    ("강릉 바닷가 숙소", 5, 1, 1, "both"),
    ("주말 호캉스 호텔 숙소", 5, 1, 1, "both"),
    ("속초 리조트 숙박", 5, 1, 1, "both"),
    ("포천 캠핑장", 5, 1, 1, "both"),
    ("주말 차박 캠핑", 5, 1, 1, "both"),
    # 6: GENERAL
    ("치과 진료", 6, 0, 0, "solo_only"),
    ("카페에서 공부", 6, 0, 1, "solo_only"),
    ("동네 맛집 저녁", 6, 1, 1, "both"),
    ("미용실 커트", 6, 0, 1, "solo_only"),
]
COLLOQUIAL_ENDINGS = [
    "가고 싶어", "가고 싶어요", "보러 가고 싶어", "예매해줘", "표 좀 잡아줘",
    "티켓 구해줘", "보러 갈래", "다녀오려고", "예약하고 싶어", "가고 싶은데",
]
HEAD_TAGS = [
    "", "", "", "", "[예약] ", "[예매] ", "[티켓팅] ", "[D-day] ",
]
CATEGORY_EMOJIS = {
    0: ["", "🚆 ", "🚄 "],
    1: ["", "⚾ ", "⚽ "],
    2: ["", "🎤 ", "🎵 "],
    3: ["", "🎭 ", "🎟️ "],
    4: ["", "🎨 ", "🛍️ "],
    5: ["", "⛺ ", "🌲 "],
    6: ["", "💻 ", "🏥 "],
}


def make_colloquial_sample():
    """[카테고리 핵심 구문 풀]과 [구어체 어미 풀]을 직교 결합해 자연어 프롬프트 샘플을 생성한다."""
    # 20% 확률로 전국 역 출발->도착 구어체 패턴 생성 (예: "18시에 부모님이랑 평택역에서 수원역에 가고 싶어")
    if random.random() < 0.22:
        dep, arr = random.sample(TRAIN_STATIONS, 2)
        core = f"{dep}에서 {arr}에" if random.random() < 0.6 else f"{dep}에서 {arr} 가는 기차"
        cat, kind, flex, pax_mode = 0, 1, 1, "both"
    else:
        core, cat, kind, flex, pax_mode = random.choice(COLLOQUIAL_CORES)

    is_multi = False if pax_mode == "solo_only" else (random.random() < 0.5)
    who = random.choice(MULTI_PREFIX if is_multi else SOLO_PREFIX)
    when = random.choice(COLLOQUIAL_TIMES)
    ending = random.choice(COLLOQUIAL_ENDINGS)

    text = " ".join(p for p in [when, who, core, ending] if p)
    return text, cat, kind, int(is_multi), flex


def make_sample():
    if random.random() < 0.30:
        return make_colloquial_sample()

    activity, cat, kind, flex, pax_mode = random.choice(CATEGORY_ACTIVITIES)
    is_multi = False if pax_mode == "solo_only" else (random.random() < 0.5)

    for _ in range(5):
        prefix = random.choice(MULTI_PREFIX if is_multi else SOLO_PREFIX)
        if is_multi:
            memo = random.choice(MULTI_MEMO)
        elif kind == 0 and flex == 0:
            memo = random.choice(FIXED_MEMO)
        else:
            memo = random.choice(SOLO_MEMO)
        tag = random.choice(MULTI_TAGS if is_multi else SOLO_TAGS)
        if pax_mode == "solo_only" or prefix or memo or tag:
            break
    else:
        memo = "같이 감" if is_multi else "혼자"

    when = random.choice(TIMES)
    slot = random.choice(SLOTS)
    head_tag = random.choice(HEAD_TAGS)
    emoji = random.choice(CATEGORY_EMOJIS.get(cat, [""]))

    # 40% 확률로 장소(@ 위치) 정보 추가
    loc_part = ""
    if random.random() < 0.40 and cat in CATEGORY_LOCATIONS:
        loc = random.choice(CATEGORY_LOCATIONS[cat])
        loc_part = f"@ {loc}"

    parts = [when, slot, prefix, activity, loc_part, tag]
    if random.random() < 0.2:
        random.shuffle(parts)
    title = head_tag + emoji + " ".join(p for p in parts if p)
    text = f"{title} / {memo}" if memo else title
    return text, cat, kind, int(is_multi), flex


def build(n=15000, out_path=None):
    out_path = Path(out_path or Path(__file__).parent / "dataset.csv")
    seen, rows = set(), []
    attempts = 0
    while len(rows) < n and attempts < n * 50:
        attempts += 1
        text, cat, kind, pax, flex = make_sample()
        if text in seen:
            continue
        seen.add(text)
        rows.append((text, cat, kind, pax, flex))
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["text", "category", "kind", "pax", "flex"])
        writer.writerows(rows)
    print(f"[data_gen] {len(rows)}건 대용량 데이터셋 저장 -> {out_path}")
    return out_path


if __name__ == "__main__":
    build()
