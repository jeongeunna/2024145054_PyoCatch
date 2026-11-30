"""
train_vision.py
1) 예매 버튼 탐지 모델(LocalGroundingNet -> vision_model.pt)
2) 포털 타일 분류 모델(PortalTileCNN -> portal_model.pt)
두 모델을 순차적으로 학습하고 픽셀 오차·명중률·추론 속도(ms)를 평가해 vision_metrics.json에 저장한다.
"""
import csv
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torch.utils.data import DataLoader, Dataset

from vision_model import CROP_SIZE, INPUT_SIZE, LocalGroundingNet, PortalTileCNN

BASE = Path(__file__).resolve().parent
DATA_DIR = BASE / "vision_data"
IMG_DIR = DATA_DIR / "images"
CROP_DIR = DATA_DIR / "portal_crops"
SEED = 42
VIEW_W, VIEW_H = 1280, 800


class ButtonDataset(Dataset):
    def __init__(self, rows, augment: bool = False):
        self.rows = rows
        self.augment = augment
        self.imgs = []
        for img_name, *_ in rows:
            arr = np.asarray(
                Image.open(IMG_DIR / img_name).convert("RGB").resize(INPUT_SIZE),
                dtype=np.float32,
            ) / 255.0
            self.imgs.append(np.transpose(arr, (2, 0, 1)))

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, idx):
        _, tid, _, cx, cy = self.rows[idx]
        arr = self.imgs[idx].copy()
        if self.augment:
            arr = np.clip(arr * random.uniform(0.88, 1.12) + random.uniform(-0.04, 0.04), 0.0, 1.0)
        return (
            torch.from_numpy(arr),
            torch.tensor(tid, dtype=torch.long),
            torch.tensor([cx, cy], dtype=torch.float32),
        )


class PortalCropDataset(Dataset):
    def __init__(self, rows, augment: bool = False):
        self.rows = rows
        self.augment = augment
        self.imgs = []
        for img_name, *_ in rows:
            arr = np.asarray(
                Image.open(CROP_DIR / img_name).convert("RGB").resize(CROP_SIZE),
                dtype=np.float32,
            ) / 255.0
            self.imgs.append(np.transpose(arr, (2, 0, 1)))

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, idx):
        _, tid, _ = self.rows[idx]
        arr = self.imgs[idx].copy()
        if self.augment:
            arr = np.clip(arr * random.uniform(0.88, 1.12) + random.uniform(-0.04, 0.04), 0.0, 1.0)
        return torch.from_numpy(arr), torch.tensor(tid, dtype=torch.long)


@torch.no_grad()
def evaluate_button(model, loader):
    model.eval()
    errs, hit_35, hit_50, total = [], 0, 0, 0
    for img, tid, xy in loader:
        pred = model(img, tid)
        dx = (pred[:, 0] - xy[:, 0]) * VIEW_W
        dy = (pred[:, 1] - xy[:, 1]) * VIEW_H
        dist = torch.sqrt(dx * dx + dy * dy)
        errs.extend(dist.tolist())
        hit_35 += int((dist <= 35.0).sum())
        hit_50 += int((dist <= 50.0).sum())
        total += len(dist)
    return {
        "mean_px_err": round(sum(errs) / max(1, total), 2),
        "hit_rate_35px": round(hit_35 / max(1, total), 4),
        "hit_rate_50px": round(hit_50 / max(1, total), 4),
        "samples": total,
    }


@torch.no_grad()
def evaluate_portal(model, loader):
    model.eval()
    correct, total = 0, 0
    for img, tid in loader:
        pred = model(img).argmax(dim=1)
        correct += int((pred == tid).sum())
        total += len(tid)
    return {"accuracy": round(correct / max(1, total), 4), "samples": total}


def train_button_model():
    with open(DATA_DIR / "labels.csv", encoding="utf-8") as f:
        rows = [(r["image"], int(r["target_id"]), r["target_name"], float(r["cx"]), float(r["cy"])) for r in csv.DictReader(f)]
    random.shuffle(rows)
    n = len(rows)
    tr, va, te = rows[: int(n * 0.7)], rows[int(n * 0.7) : int(n * 0.85)], rows[int(n * 0.85) :]
    print(f"[button_model] train={len(tr)} val={len(va)} test={len(te)}")

    tr_loader = DataLoader(ButtonDataset(tr, augment=True), batch_size=32, shuffle=True)
    va_loader = DataLoader(ButtonDataset(va), batch_size=64)
    te_loader = DataLoader(ButtonDataset(te), batch_size=64)

    model = LocalGroundingNet()
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    epochs = 20
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    loss_fn = nn.SmoothL1Loss(beta=0.02)

    best_err = float("inf")
    for ep in range(1, epochs + 1):
        model.train()
        for img, tid, xy in tr_loader:
            opt.zero_grad()
            loss = loss_fn(model(img, tid), xy)
            loss.backward()
            opt.step()
        sched.step()
        vres = evaluate_button(model, va_loader)
        if vres["mean_px_err"] <= best_err:
            best_err = vres["mean_px_err"]
            torch.save(model.state_dict(), BASE / "vision_model.pt")
        if ep == 1 or ep % 5 == 0 or ep == epochs:
            print(f"  epoch {ep:2d} val_err={vres['mean_px_err']:.2f}px hit@35px={vres['hit_rate_35px']:.4f}")

    model.load_state_dict(torch.load(BASE / "vision_model.pt", map_location="cpu"))
    test_res = evaluate_button(model, te_loader)

    model.eval()
    dummy_img = torch.rand(1, 3, INPUT_SIZE[1], INPUT_SIZE[0])
    dummy_tid = torch.tensor([6], dtype=torch.long)
    with torch.no_grad():
        for _ in range(10):
            model(dummy_img, dummy_tid)
        t0 = time.perf_counter()
        for _ in range(100):
            model(dummy_img, dummy_tid)
    return {
        **test_res,
        "latency_ms": round((time.perf_counter() - t0) / 100 * 1000, 2),
        "size_mb": round((BASE / "vision_model.pt").stat().st_size / 1024 / 1024, 3),
    }


def train_portal_model():
    with open(DATA_DIR / "portal_labels.csv", encoding="utf-8") as f:
        rows = [(r["image"], int(r["target_id"]), r["target_name"]) for r in csv.DictReader(f)]
    random.shuffle(rows)
    n = len(rows)
    tr, va, te = rows[: int(n * 0.7)], rows[int(n * 0.7) : int(n * 0.85)], rows[int(n * 0.85) :]
    print(f"[portal_model] train={len(tr)} val={len(va)} test={len(te)}")

    tr_loader = DataLoader(PortalCropDataset(tr, augment=True), batch_size=32, shuffle=True)
    va_loader = DataLoader(PortalCropDataset(va), batch_size=64)
    te_loader = DataLoader(PortalCropDataset(te), batch_size=64)

    model = PortalTileCNN()
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    loss_fn = nn.CrossEntropyLoss()
    epochs = 20

    best_acc = 0.0
    for ep in range(1, epochs + 1):
        model.train()
        for img, tid in tr_loader:
            opt.zero_grad()
            loss = loss_fn(model(img), tid)
            loss.backward()
            opt.step()
        vres = evaluate_portal(model, va_loader)
        if vres["accuracy"] >= best_acc:
            best_acc = vres["accuracy"]
            torch.save(model.state_dict(), BASE / "portal_model.pt")
        if ep == 1 or ep % 5 == 0 or ep == epochs:
            print(f"  epoch {ep:2d} val_acc={vres['accuracy']:.4f}")

    model.load_state_dict(torch.load(BASE / "portal_model.pt", map_location="cpu"))
    test_res = evaluate_portal(model, te_loader)
    return {
        **test_res,
        "size_mb": round((BASE / "portal_model.pt").stat().st_size / 1024 / 1024, 3),
    }


def main():
    random.seed(SEED)
    torch.manual_seed(SEED)
    btn_report = train_button_model()
    portal_report = train_portal_model()
    report = {"button_grounding": btn_report, "portal_classifier": portal_report}
    (BASE / "vision_metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n[자체 비전 모델 최종 평가]")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
