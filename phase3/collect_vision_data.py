"""
collect_vision_data.py
Playwright + Domain Randomization(색상·배경·위치·순서 무작위 변형)을 이용해
자체 비전 모델(LocalGroundingNet) 학습용 스크린샷과 정답 좌표 데이터셋을 자동 수집한다.

생성 결과:
  - phase3/vision_data/images/*.jpg  (320x200 학습용 캡처 이미지)
  - phase3/vision_data/labels.csv    (image, target_id, target_name, cx, cy)
  - phase3/vision_data/preview_grid.jpg (수집 데이터 시각 검증용 3x3 타겟 표시 그리드)
"""
import csv
import io
import random
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent
PHASE2 = BASE.parent / "phase2"
OUT_DIR = BASE / "vision_data"
IMG_DIR = OUT_DIR / "images"
CROP_DIR = OUT_DIR / "portal_crops"

VIEWPORT = {"width": 1280, "height": 800}
SAVE_SIZE = (320, 200)
CROP_SIZE = (160, 96)  # 포털 카드 1개 고해상도 크롭 크기 (한글 텍스트 가독성 유지)

TARGET_MAP = {
    "TRAIN": 0,
    "BASEBALL": 1,
    "CONCERT": 2,
    "MUSICAL": 3,
    "POPUP": 4,
    "CAMPING": 5,
    "RESERVE_BTN": 6,
}

# Domain Randomization용 색상/배경 풀 (단순 색상 규칙 ColorBlob의 한계를 극복하기 위해 다양화)
BG_COLORS = ["#f8fafc", "#ffffff", "#f1f5f9", "#fffbeb", "#f0fdf4", "#eff6ff", "#1e293b", "#0f172a"]
BTN_COLORS = ["#7c3aed", "#2563eb", "#059669", "#ea580c", "#dc2626", "#0f172a", "#db2777", "#0891b2"]


def _save_resized_jpeg(png_bytes: bytes, path: Path) -> None:
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    img = img.resize(SAVE_SIZE, Image.Resampling.BILINEAR)
    img.save(path, format="JPEG", quality=85)


def _get_box_px(page, selector: str):
    rect = page.evaluate(
        """(sel) => {
            const el = document.querySelector(sel);
            if (!el) return null;
            const r = el.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) return null;
            return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, x: r.left + r.width / 2, y: r.top + r.height / 2 };
        }""",
        selector,
    )
    return rect


def _get_center_norm(page, selector: str):
    rect = _get_box_px(page, selector)
    if not rect:
        return None
    cx = rect["x"] / VIEWPORT["width"]
    cy = rect["y"] / VIEWPORT["height"]
    if not (0.02 <= cx <= 0.98 and 0.02 <= cy <= 0.98):
        return None
    return round(cx, 5), round(cy, 5)


def build_preview_grid(rows, out_path: Path, count: int = 9) -> None:
    """수집된 이미지 중 무작위 9장에 정답 좌표(cx, cy) 십자선을 그려 시각 검증용 그리드를 만든다."""
    samples = random.sample(rows, min(count, len(rows)))
    cols, cell_w, cell_h = 3, SAVE_SIZE[0], SAVE_SIZE[1]
    grid = Image.new("RGB", (cols * cell_w, ((len(samples) + cols - 1) // cols) * cell_h), "#0f172a")

    for idx, (img_name, tid, tname, cx, cy) in enumerate(samples):
        tile = Image.open(IMG_DIR / img_name).convert("RGB")
        draw = ImageDraw.Draw(tile)
        px, py = int(cx * cell_w), int(cy * cell_h)
        draw.rectangle([px - 22, py - 10, px + 22, py + 10], outline="#ef4444", width=2)
        draw.line([px - 8, py, px + 8, py], fill="#22c55e", width=2)
        draw.line([px, py - 8, px, py + 8], fill="#22c55e", width=2)
        draw.rectangle([4, 4, 130, 20], fill="#0f172a")
        draw.text((8, 6), f"{tname} ({cx:.2f},{cy:.2f})", fill="#4ade80")
        gx, gy = (idx % cols) * cell_w, (idx // cols) * cell_h
        grid.paste(tile, (gx, gy))

    grid.save(out_path, format="JPEG", quality=90)


def collect(n_portal: int = 80, n_train_site: int = 250, n_ticket_site: int = 250) -> None:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    CROP_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    crop_rows = []
    img_idx = 0
    crop_idx = 0

    portal_url = (PHASE2 / "mock_portal.html").resolve().as_uri()
    train_url = (PHASE2 / "mock_site.html").resolve().as_uri()
    ticket_url = (PHASE2 / "mock_ticket_site.html").resolve().as_uri()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport=VIEWPORT, device_scale_factor=1)

        # 1) 포털 화면 수집: 카드별 선명한 고해상도 크롭(160x96) 저장
        page.goto(portal_url)
        page.wait_for_timeout(300)
        for i in range(n_portal):
            page.evaluate("() => window.shuffleTiles && window.shuffleTiles()")
            bg = random.choice(BG_COLORS)
            pad_top = random.randint(0, 40)
            page.evaluate(
                """([bg, padTop, colors]) => {
                    document.body.style.background = bg;
                    document.body.style.paddingTop = padTop + 'px';
                    document.querySelectorAll('.tile-badge').forEach((el) => {
                        el.style.background = colors[Math.floor(Math.random() * colors.length)];
                    });
                }""",
                [bg, pad_top, BTN_COLORS],
            )
            page.wait_for_timeout(30)
            png = page.screenshot()
            full_img = Image.open(io.BytesIO(png)).convert("RGB")

            for cat_key in ["TRAIN", "BASEBALL", "CONCERT", "MUSICAL", "POPUP", "CAMPING"]:
                box = _get_box_px(page, f'.card[data-category="{cat_key}"]')
                if not box:
                    continue
                crop_idx += 1
                cname = f"crop_{crop_idx:04d}.jpg"
                card_img = full_img.crop((int(box["left"]), int(box["top"]), int(box["right"]), int(box["bottom"])))
                card_img.resize(CROP_SIZE, Image.Resampling.BILINEAR).save(CROP_DIR / cname, format="JPEG", quality=88)
                crop_rows.append((cname, TARGET_MAP[cat_key], cat_key))

        # 2) 기차 예매 사이트 수집
        page.goto(train_url)
        page.wait_for_timeout(300)
        for i in range(n_train_site):
            page.evaluate("() => { window.triggerCancellation && window.triggerCancellation(); window.shuffleUILayout && window.shuffleUILayout(); }")
            bg = random.choice(BG_COLORS)
            btn_c = random.choice(BTN_COLORS)
            scroll_y = random.randint(0, 120)
            page.evaluate(
                """([bg, btnC, sy]) => {
                    document.body.style.background = bg;
                    const btn = document.getElementById('reserveBtn');
                    if (btn) btn.style.background = btnC;
                    window.scrollTo(0, sy);
                }""",
                [bg, btn_c, scroll_y],
            )
            page.wait_for_timeout(30)
            pt = _get_center_norm(page, "#reserveBtn")
            if pt:
                img_idx += 1
                img_name = f"img_{img_idx:04d}.jpg"
                _save_resized_jpeg(page.screenshot(), IMG_DIR / img_name)
                rows.append((img_name, TARGET_MAP["RESERVE_BTN"], "RESERVE_BTN", pt[0], pt[1]))

        # 3) 통합 문화/여가 티켓 사이트 수집
        cats = ["BASEBALL", "CONCERT", "MUSICAL", "POPUP", "CAMPING"]
        for i in range(n_ticket_site):
            cat = cats[i % len(cats)]
            page.goto(f"{ticket_url}?cat={cat}")
            page.evaluate("() => { window.triggerCancellation && window.triggerCancellation(); window.shuffleUILayout && window.shuffleUILayout(); }")
            bg = random.choice(BG_COLORS)
            btn_c = random.choice(BTN_COLORS)
            scroll_y = random.randint(0, 100)
            page.evaluate(
                """([bg, btnC, sy]) => {
                    document.body.style.background = bg;
                    const btn = document.getElementById('reserveBtn');
                    if (btn) btn.style.background = btnC;
                    window.scrollTo(0, sy);
                }""",
                [bg, btn_c, scroll_y],
            )
            page.wait_for_timeout(30)
            pt = _get_center_norm(page, "#reserveBtn")
            if pt:
                img_idx += 1
                img_name = f"img_{img_idx:04d}.jpg"
                _save_resized_jpeg(page.screenshot(), IMG_DIR / img_name)
                rows.append((img_name, TARGET_MAP["RESERVE_BTN"], "RESERVE_BTN", pt[0], pt[1]))

        browser.close()

    labels_path = OUT_DIR / "labels.csv"
    with open(labels_path, mode="w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["image", "target_id", "target_name", "cx", "cy"])
        writer.writerows(rows)

    crop_labels_path = OUT_DIR / "portal_labels.csv"
    with open(crop_labels_path, mode="w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["image", "target_id", "target_name"])
        writer.writerows(crop_rows)

    preview_path = OUT_DIR / "preview_grid.jpg"
    build_preview_grid(rows, preview_path)
    print(f"[collect] 버튼 이미지 {img_idx}장 / 포털 크롭 {crop_idx}장 수집 완료")


if __name__ == "__main__":
    collect()
