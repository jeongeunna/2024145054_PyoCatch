"""
calendar_ai.py
카테고리 6종(기차, 야구, 콘서트, 뮤지컬, 팝업, 캠핑, 일반) 자동 판별 추론 엔진.
"""
import json
import re
import threading
from pathlib import Path
import torch
from model import MultiTaskCharCNN, encode

BASE = Path(__file__).parent

# 미학습 지역명·구어체 프롬프트(예: "평택역에서 수원역에 가고 싶어")를 보정하는 도메인 힌트
_DOMAIN_HINTS = [
    (0, re.compile(r"(기차|열차|ktx|srt|itx|무궁화|새마을|역에서.*역|[가-힣]+역.*(가고|타고|출발|예매))", re.IGNORECASE)),
    (1, re.compile(r"(야구|직관|축구|경기|잠실|고척|사직|위즈파크|라이온즈|챔피언스|롤파크)")),
    (2, re.compile(r"(콘서트|페스티벌|팬미팅|라이브|내한|체조경기장|아레나)")),
    (3, re.compile(r"(뮤지컬|연극|오페라|대극장|샤롯데|블루스퀘어|예술의전당)")),
    (4, re.compile(r"(팝업|전시|미술관|박람회|성수동)")),
    (5, re.compile(r"(캠핑|글램핑|야영장|휴양림|차박|펜션|풀빌라|리조트|숙소)")),
]

# 카테고리 매핑 테이블
CATEGORY_NAMES = {
    0: "기차(KTX)",
    1: "프로야구",
    2: "콘서트",
    3: "뮤지컬/연극",
    4: "팝업/전시",
    5: "캠핑/글램핑",
    6: "일반 일정",
}

CATEGORY_ROUTING = {
    0: "TRAIN",
    1: "BASEBALL",
    2: "CONCERT",
    3: "MUSICAL",
    4: "POPUP",
    5: "CAMPING",
    6: "GENERAL",
}


class CalendarAnalyzer:
    def __init__(self):
        self._lock = threading.RLock()
        self.reload()

    def reload(self) -> None:
        """디스크의 model.pt와 vocab.json을 안전하게 다시 로드(Hot-Reload)한다."""
        model_path, vocab_path = BASE / "model.pt", BASE / "vocab.json"
        if not model_path.exists() or not vocab_path.exists():
            raise FileNotFoundError("model.pt가 없습니다. 먼저 `python train.py`를 실행하세요.")
        vocab = json.loads(vocab_path.read_text(encoding="utf-8"))
        model = MultiTaskCharCNN(vocab_size=len(vocab) + 2)
        model.load_state_dict(torch.load(model_path, map_location="cpu"))
        model.eval()
        with self._lock:
            self.vocab = vocab
            self.model = model

    @torch.no_grad()
    def analyze(self, title: str, memo: str = "", location: str = "") -> dict:
        parts = [title]
        if location:
            parts.append(f"@ {location}")
        full_title = " ".join(parts)
        text = f"{full_title} / {memo}" if memo else full_title
        with self._lock:
            x = torch.tensor([encode(text, self.vocab)])
            cat_o, kind_o, pax_o, flex_o = self.model(x)

        cat_id = int(cat_o.argmax(1))
        pax_id = int(pax_o.argmax(1))
        kind_id = int(kind_o.argmax(1))
        flex_id = int(flex_o.argmax(1))

        conf = float(torch.softmax(cat_o, 1).max())

        # 명확한 도메인 키워드(펜션, 기차역, 야구, 뮤지컬 등)가 있으면 모델 오분류(과신)도 즉시 보정
        for hint_cat_id, pattern in _DOMAIN_HINTS:
            if pattern.search(text):
                if cat_id != hint_cat_id:
                    cat_id = hint_cat_id
                    conf = max(conf, 0.92)
                break

        return {
            "text": text,
            "category_id": cat_id,
            "category_name": CATEGORY_NAMES.get(cat_id, "기타"),
            "category_key": CATEGORY_ROUTING.get(cat_id, "GENERAL"),
            "is_leisure": bool(kind_id),
            "party_size": "2인 이상 연석" if pax_id else "1인석",
            "can_swap": bool(flex_id),
            "confidence": round(conf, 3),
        }

    def analyze_many(self, events):
        results = []
        for ev in events:
            if len(ev) >= 3:
                results.append(self.analyze(ev[0], ev[1] or "", ev[2] or ""))
            elif len(ev) == 2:
                results.append(self.analyze(ev[0], ev[1] or ""))
            else:
                results.append(self.analyze(ev[0]))
        return results


if __name__ == "__main__":
    analyzer = CalendarAnalyzer()
    test_cases = [
        ("금요일 저녁 민수랑 칼퇴 후 야구장 직관", "같이 가기로 함", "잠실야구장"),
        ("토요일 친구와 데이식스 콘서트 티켓팅", "2명 함께", "KSPO DOME"),
        ("수요일 면접 준비", "", "회사 대회의실"),
        ("일요일 뮤지컬 관람", "데이트", "샤롯데씨어터"),
        ("내일 부산 출장 KTX 107호", "혼자 출장", "서울역"),
        ("주말 가평 글램핑 예약 취소표", "엄마랑 아빠랑", "가평 자연휴양림"),
        ("성수 캐릭터 팝업스토어 사전예약", "혼자 방문", "성수동 스페이스"),
        ("토요일 더현대 서울 팝업", "여친이랑 데이트", "더현대 서울"),
        ("임영웅 전국투어 콘서트 티켓팅", "부모님 모시고 2매", "상암월드컵경기장"),
        ("한화 vs KIA 야구 관람", "둘이서 직관", "광주기아챔피언스필드"),
    ]
    print("\n=== 카테고리 자율 분류 딥러닝 테스트 (장소/위치 포함) ===")
    for title, memo, loc in test_cases:
        res = analyzer.analyze(title, memo, loc)
        memo_tag = f" ({memo})" if memo else ""
        loc_tag = f" @ {loc}" if loc else ""
        print(f"[{res['category_name']}] {title}{loc_tag}{memo_tag} -> {res['party_size']} (확신도: {res['confidence']})")
