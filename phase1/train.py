"""
train.py
멀티태스크 char-CNN 학습 및 평가 스크립트 (12,000건 대규모 데이터셋 + 장소/이모지/실전 검증).
"""
import csv
import json
import random
import sys
import time
from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from data_gen import build
from db_dataset import load_db_rows, load_verified_rows
from model import MultiTaskCharCNN, encode

BASE = Path(__file__).parent
TASKS = ["category", "kind", "pax", "flex"]
SEED = 42
EPOCHS = 18
VERIFIED_WEIGHT = 10  # 사용자 오답 교정/확정 데이터 가중치(오버샘플링 배수)

# 학습 생성기에 그대로 넣지 않은 '처음 보는 현실 문장' 검증 세트 (23문항)
# (text, expected_category, expected_kind, expected_pax, expected_flex)
REALISTIC_EVAL = [
    ("일요일 샤롯데 오페라의 유령 뮤지컬 / 데이트", 3, 1, 1, 1),
    ("금요일 성수 신상 팝업스토어 / 여친이랑 주말 데이트", 4, 1, 1, 1),
    ("토욜 잠실 LG 트윈스 야구 직관 / 친구 2명 함께", 1, 1, 1, 1),
    ("수서역 SRT 부산행 기차표 / 혼자 출장", 0, 0, 0, 0),
    ("다음주 강원도 인제 글램핑 1박 / 엄마랑 아빠랑", 5, 1, 1, 1),
    ("목요일 저녁 블루스퀘어 킹키부츠 / 남자친구랑 2매", 3, 1, 1, 1),
    ("이번 주말 난지공원 락페스티벌 / 동기들이랑 연석", 2, 1, 1, 1),
    ("오늘 오후 카페 자격증 공부 / 혼자 조용히", 6, 0, 0, 1),
    ("토요일 점심 동네 맛집 혼밥 / 개인 시간", 6, 1, 0, 1),
    ("내일 오전 치과 임플란트 수술 진료 / 변경 불가", 6, 0, 0, 0),
    ("토요일 더현대 팝업 오픈런 / 나혼자 구경", 4, 1, 0, 1),
    ("금요일 오후 여수행 KTX 예매 / 가족 여행", 0, 1, 1, 1),
    ("수요일 오후 2시 하반기 최종 면접", 6, 0, 0, 0),
    ("일요일 고척스카이돔 야구 / 동생이랑 둘이서", 1, 1, 1, 1),
    ("토요일 밤 싸이 흠뻑쇼 스탠딩 / 우리끼리 2매", 2, 1, 1, 1),
    ("주말 태안 오토캠핑장 예약 / 1인 단독", 5, 1, 0, 1),
    ("[예매] 예술의전당 사진전 / 소개팅", 4, 1, 1, 1),
    ("[티켓팅] 🎤 데이식스 단독 콘서트 @ 올림픽체조경기장 KSPO DOME / 2명 연석", 2, 1, 1, 1),
    ("[예매] ⚾ 한화 vs KIA 경기 @ 광주기아챔피언스필드 / 친구랑 둘이서", 1, 1, 1, 1),
    ("주말 데이트 @ 샤롯데씨어터 / 여친이랑", 3, 1, 1, 1),
    ("임영웅 전국투어 콘서트 @ 상암월드컵경기장 / 부모님 모시고 2매", 2, 1, 1, 1),
    ("롤드컵 결승전 직관 @ 롤파크 / 혼자 예매", 1, 1, 0, 1),
    ("오후 3시 정형외과 도수 물리치료 @ 연세치과 / 변경 불가", 6, 0, 0, 0),
    ("18시에 부모님이랑 평택역에서 수원역에 가고 싶어", 0, 1, 1, 1),
    ("주말에 친구랑 잠실에서 야구 직관 보러 가고 싶어", 1, 1, 1, 1),
    ("금요일 저녁에 여자친구랑 샤롯데에서 뮤지컬 예매해줘", 3, 1, 1, 1),
    ("혼자 성수동 팝업스토어 구경 다녀오려고", 4, 1, 0, 1),
    ("평창에서 펜션을 잡고 싶어", 5, 1, 0, 1),
]


def load_dataset(use_db=False, only_db=False):
    # 1) DB 과거 일정 데이터 로드 (옵션 요청 시에만)
    db_rows = []
    if use_db or only_db:
        raw_db = load_db_rows(include_seed=True)
        db_rows = list({r[0]: r for r in raw_db}.values())

    # 2) DB 데이터로만 학습하는 경우 (합성 데이터셋 CSV 건너뜀)
    if only_db:
        print(f"[data] DB 과거 일정으로만 학습: 총 {len(db_rows)}건 (기존 합성 CSV 제외)")
        return db_rows

    # 3) 기본 방식: dataset.csv 로드 (파일이 없으면 build로 생성)
    csv_path = BASE / "dataset.csv"
    if not csv_path.exists():
        build(n=15000, out_path=csv_path)
    with open(csv_path, encoding="utf-8") as f:
        rows = [
            (r["text"], int(r["category"]), int(r["kind"]), int(r["pax"]), int(r["flex"]))
            for r in csv.DictReader(f)
        ]
    print(f"[data] dataset.csv 파일에서 {len(rows)}건 로드 완료")

    # 4) DB 병합 요청 시에만 합치기
    if use_db and db_rows:
        seen = {r[0] for r in rows}
        db_unique = [r for r in db_rows if r[0] not in seen]
        rows += db_unique
        print(f"[data] 합성 {len(rows) - len(db_unique)}건 + DB 과거일정 {len(db_unique)}건 병합 완료")
    return rows


def build_vocab(rows):
    chars = sorted({c for text, *_ in rows for c in text})
    return {c: i + 2 for i, c in enumerate(chars)}


def to_tensors(rows, vocab):
    x = torch.tensor([encode(t, vocab) for t, *_ in rows])
    y = torch.tensor([[r[1], r[2], r[3], r[4]] for r in rows])
    return TensorDataset(x, y)


@torch.no_grad()
def evaluate(model, loader):
    model.eval()
    preds = {t: [] for t in TASKS}
    labels = {t: [] for t in TASKS}
    for x, y in loader:
        outs = model(x)
        for i, t in enumerate(TASKS):
            preds[t] += outs[i].argmax(1).tolist()
            labels[t] += y[:, i].tolist()
    result = {}
    for t in TASKS:
        acc = sum(p == l for p, l in zip(preds[t], labels[t])) / len(labels[t])
        result[t] = {"accuracy": round(acc, 4)}
    return result


@torch.no_grad()
def evaluate_realistic(model, vocab):
    """데이터 생성기에 없는 실전 문장으로 일반화 성능과 오분류 케이스를 점검한다."""
    model.eval()
    loader = DataLoader(to_tensors(REALISTIC_EVAL, vocab), batch_size=len(REALISTIC_EVAL))
    summary = evaluate(model, loader)
    mistakes = []
    for text, cat, kind, pax, flex in REALISTIC_EVAL:
        x = torch.tensor([encode(text, vocab)])
        outs = model(x)
        pred = tuple(int(o.argmax(1)) for o in outs)
        gold = (cat, kind, pax, flex)
        if pred != gold:
            mistakes.append({"text": text, "expected": gold, "predicted": pred})
    return {"summary": summary, "total": len(REALISTIC_EVAL), "mistakes": mistakes}


def measure_latency(model, vocab, runs=200):
    model.eval()
    sample = torch.tensor([encode("금요일 저녁 친구와 잠실 야구장 직관 @ 잠실야구장 / 같이 가기로 함", vocab)] * 14)
    with torch.no_grad():
        for _ in range(20):
            model(sample)
        start = time.perf_counter()
        for _ in range(runs):
            model(sample)
    return round((time.perf_counter() - start) / runs * 1000, 2)


def main():
    random.seed(SEED)
    torch.manual_seed(SEED)

    # 기본값: dataset.csv만 로드
    # 옵션: --with-db (합성 + DB 병합), --only-db (DB만)
    rows = load_dataset(use_db="--with-db" in sys.argv, only_db="--only-db" in sys.argv)
    verified_rows = load_verified_rows()
    if not rows and not verified_rows:
        print("[error] 학습할 데이터가 없습니다. DB를 확인하세요.")
        return

    # 사용자 교정/검증 데이터와 겹치는 기존 오답/의사라벨 행은 제거해 충돌을 막는다.
    verified_texts = {r[0] for r in verified_rows}
    if verified_texts:
        rows = [r for r in rows if r[0] not in verified_texts]

    random.shuffle(rows)
    n = len(rows)
    train_rows, val_rows, test_rows = rows[: int(n * .7)], rows[int(n * .7): int(n * .85)], rows[int(n * .85):]

    # 검증된 정답 데이터는 학습 세트에만 VERIFIED_WEIGHT배 가중 반영해 모델이 확실히 기억하게 한다.
    if verified_rows:
        train_rows = train_rows + verified_rows * VERIFIED_WEIGHT
        random.shuffle(train_rows)
        print(f"[active-learning] 사용자 교정/검증 데이터 {len(verified_rows)}건 × {VERIFIED_WEIGHT}배 가중 반영")

    if not val_rows:
        val_rows = train_rows
    if not test_rows:
        test_rows = train_rows
    vocab = build_vocab(rows + verified_rows)
    print(f"[train] train={len(train_rows)} val={len(val_rows)} test={len(test_rows)} vocab={len(vocab)}")

    bs = min(64, max(4, len(train_rows) // 4)) if len(train_rows) >= 8 else len(train_rows)
    train_loader = DataLoader(to_tensors(train_rows, vocab), batch_size=bs, shuffle=True)
    val_loader = DataLoader(to_tensors(val_rows, vocab), batch_size=bs)
    test_loader = DataLoader(to_tensors(test_rows, vocab), batch_size=bs)

    model = MultiTaskCharCNN(vocab_size=len(vocab) + 2)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-2)
    loss_fn = nn.CrossEntropyLoss()

    best_val, history = 0.0, []
    for epoch in range(1, EPOCHS + 1):
        model.train()
        total = 0.0
        for x, y in train_loader:
            optimizer.zero_grad()
            outs = model(x)
            loss = sum(loss_fn(outs[i], y[:, i]) for i in range(len(TASKS)))
            loss.backward()
            optimizer.step()
            total += loss.item()
        val = evaluate(model, val_loader)
        val_mean = sum(v["accuracy"] for v in val.values()) / len(TASKS)
        history.append({"epoch": epoch, "train_loss": round(total / len(train_loader), 4), "val_acc": round(val_mean, 4)})
        print(f"epoch {epoch:2d} loss={history[-1]['train_loss']:.4f} val_mean_acc={val_mean:.4f}")
        if val_mean >= best_val:
            best_val = val_mean
            torch.save(model.state_dict(), BASE / "model.pt")

    model.load_state_dict(torch.load(BASE / "model.pt"))
    test = evaluate(model, test_loader)
    realistic = evaluate_realistic(model, vocab)
    size_mb = round((BASE / "model.pt").stat().st_size / 1024 / 1024, 3)
    latency = measure_latency(model, vocab)

    (BASE / "vocab.json").write_text(json.dumps(vocab, ensure_ascii=False), encoding="utf-8")
    report = {
        "test": test,
        "realistic_eval": realistic,
        "model_size_mb": size_mb,
        "latency_ms_14events": latency,
        "history": history,
    }
    (BASE / "metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n[최종 평가 결과]")
    print(json.dumps({
        "test": test,
        "realistic_eval_summary": realistic["summary"],
        "realistic_mistakes": len(realistic["mistakes"]),
        "model_size_mb": size_mb,
        "latency_ms_14events": latency,
    }, ensure_ascii=False, indent=2))
    if realistic["mistakes"]:
        print("\n[실전 문장 오분류 목록]")
        for m in realistic["mistakes"]:
            print(f" - {m['text']} | 정답={m['expected']} 예측={m['predicted']}")


if __name__ == "__main__":
    main()
