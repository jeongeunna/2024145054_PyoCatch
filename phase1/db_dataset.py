"""
db_dataset.py
서버 DB(calendar_events)의 과거 일정을 학습 데이터 행으로 변환한다.
기존 합성 데이터셋 생성(data_gen.build)은 건드리지 않고, '추가 소스'로만 병합된다.

주의: DB 라벨은 사용자가 직접 검수한 정답이 아니라 서비스가 분석해 저장한 값(의사 라벨)이다.
      그래서 테스트용 시드 일정은 제외해 모델이 자기 예측을 다시 학습하는 순환을 줄인다.
"""
import csv
import sqlite3
import threading
from pathlib import Path
from typing import List, Tuple

DB_PATH = Path(__file__).resolve().parent.parent / "server" / "pyocatch.db"
CSV_PATH = Path(__file__).resolve().parent / "dataset.csv"
VERIFIED_CSV_PATH = Path(__file__).resolve().parent / "verified_corrections.csv"
_csv_lock = threading.Lock()

# calendar_ai.CATEGORY_ROUTING 의 역매핑 (DB의 category_key -> 모델 클래스 id)
CATEGORY_KEY_TO_ID = {
    "TRAIN": 0, "BASEBALL": 1, "CONCERT": 2, "MUSICAL": 3,
    "POPUP": 4, "CAMPING": 5, "GENERAL": 6,
}

Row = Tuple[str, int, int, int, int]  # (text, category, kind, pax, flex)


def _to_text(title: str, location: str, memo: str) -> str:
    """calendar_ai.analyze 와 동일한 입력 포맷을 써야 학습/추론 분포가 어긋나지 않는다."""
    head = f"{title} @ {location}" if location else title
    return f"{head} / {memo}" if memo else head


def load_db_rows(db_path: Path = DB_PATH, include_seed: bool = False) -> List[Row]:
    """DB 일정을 (text, category, kind, pax, flex) 행으로 반환. DB가 없거나 비어 있으면 빈 리스트."""
    if not Path(db_path).exists():
        return []

    query = "SELECT title, location, memo, category_key, is_hobby, party_size, can_swap FROM calendar_events"
    if not include_seed:
        query += " WHERE id NOT LIKE 'seed_%' AND title NOT LIKE '[PyoCatch_Test]%'"

    try:
        with sqlite3.connect(db_path) as conn:
            records = conn.execute(query).fetchall()
    except sqlite3.Error as e:
        # 학습 전체가 DB 문제로 멈추지 않도록 경고만 남기고 기존 데이터셋으로 진행한다.
        print(f"[db_dataset] DB 읽기 실패, 건너뜀: {e}")
        return []

    rows: List[Row] = []
    for title, location, memo, cat_key, is_hobby, party_size, can_swap in records:
        if not (title or "").strip() or cat_key not in CATEGORY_KEY_TO_ID:
            continue
        rows.append((
            _to_text(title.strip(), (location or "").strip(), (memo or "").strip()),
            CATEGORY_KEY_TO_ID[cat_key],
            int(bool(is_hobby)),
            0 if party_size == "1인석" else 1,
            int(bool(can_swap)),
        ))
    return rows


def sync_db_to_csv(
    db_path: Path = DB_PATH,
    csv_path: Path = CSV_PATH,
    include_seed: bool = False,
) -> int:
    """
    DB에 저장된 과거/신규 일정 중 dataset.csv에 없는 문장만 골라 파일 맨 아래에 영구 추가한다.
    반환값: 새로 추가된 행의 개수.
    """
    db_rows = load_db_rows(db_path=db_path, include_seed=include_seed)
    if not db_rows:
        return 0

    with _csv_lock:
        seen = set()
        file_exists = csv_path.exists()
        needs_newline = False

        if file_exists:
            with open(csv_path, encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    seen.add(r["text"])
            # 파일 끝에 개행이 없으면 줄이 이어붙지 않도록 보정
            raw_bytes = csv_path.read_bytes()
            if raw_bytes and not raw_bytes.endswith((b"\n", b"\r")):
                needs_newline = True

        new_rows = []
        for row in db_rows:
            if row[0] not in seen:
                seen.add(row[0])
                new_rows.append(row)

        if not new_rows:
            return 0

        with open(csv_path, mode="a", encoding="utf-8", newline="") as f:
            if needs_newline:
                f.write("\n")
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(["text", "category", "kind", "pax", "flex"])
            writer.writerows(new_rows)

        return len(new_rows)


def save_verified_sample(
    text: str,
    category_key: str,
    party_size: str = "1인석",
    verified_path: Path = VERIFIED_CSV_PATH,
) -> bool:
    """
    사용자가 직접 교정했거나 예매를 확정해 검증된 정답 라벨을 verified_corrections.csv에 기록한다.
    새로운 문장이거나 기존 라벨이 수정된 경우 True를 반환한다.
    """
    clean_text = (text or "").strip()
    if not clean_text or category_key not in CATEGORY_KEY_TO_ID:
        return False

    cat_id = CATEGORY_KEY_TO_ID[category_key]
    kind = 1 if cat_id != 6 else 0
    pax = 0 if party_size == "1인석" else 1
    flex = 1
    new_row: Row = (clean_text, cat_id, kind, pax, flex)

    with _csv_lock:
        existing = {}
        if verified_path.exists():
            with open(verified_path, encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    existing[r["text"]] = (
                        r["text"],
                        int(r["category"]),
                        int(r["kind"]),
                        int(r["pax"]),
                        int(r["flex"]),
                    )

        # 이미 동일한 정답으로 등록돼 있다면 재저장/재학습 불필요
        if existing.get(clean_text) == new_row:
            return False

        existing[clean_text] = new_row
        with open(verified_path, mode="w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["text", "category", "kind", "pax", "flex"])
            writer.writerows(existing.values())
        return True


def load_verified_rows(verified_path: Path = VERIFIED_CSV_PATH) -> List[Row]:
    """사용자 교정/검증된 정답 데이터셋을 로드한다."""
    if not verified_path.exists():
        return []
    with _csv_lock:
        with open(verified_path, encoding="utf-8", newline="") as f:
            return [
                (r["text"], int(r["category"]), int(r["kind"]), int(r["pax"]), int(r["flex"]))
                for r in csv.DictReader(f)
            ]
