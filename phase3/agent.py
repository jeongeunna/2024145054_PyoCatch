"""
agent.py
Playwright로 통합 포털(mock_portal.html)을 열고:
1) 1단계 딥러닝이 분류한 카테고리(TRAIN, BASEBALL, CONCERT, MUSICAL, POPUP, CAMPING) 타일을
   포털 화면 스크린샷에서 시각적으로 찾아 마우스 클릭으로 진입한다. (하드코딩 URL 점프 없음)
2) 진입한 예매 사이트에서 취소표가 발생하면(버튼 위치가 바뀌어도) 화면 스크린샷으로 예매 버튼을 찾아 클릭한다.
3) 결제창이 열리면 카드 번호·유효기간·비밀번호 앞 2자리를 자동으로 타이핑해 채워 두고,
   최종 '결제하기' 버튼 직전에서 멈춰 사용자의 스마트폰 수동 승인을 기다린다.

사용법:
  python agent.py --mode demo --category BASEBALL --shuffle
  python agent.py --mode demo --category CONCERT --shuffle
  python agent.py --mode benchmark --trials 20 --headless
"""
import argparse
import base64
import io
import json
import time
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from detector import CATEGORY_KR, make_detector

PHASE2_DIR = Path(__file__).parent.parent / "phase2"
PORTAL_URL = (PHASE2_DIR / "mock_portal.html").resolve().as_uri()
VIEWPORT = {"width": 1280, "height": 800}
POLL_INTERVAL_SEC = 0.1
WATCH_TIMEOUT_SEC = 20
LAYOUT_SETTLE_SEC = 0.6


def make_preview_data_url(png_bytes: bytes, point=None, width: int = 640) -> str:
    """스크린샷에 AI 탐지 좌표 타겟 박스를 그려 모바일 전송용 경량 JPEG Data URL을 만든다."""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    if point:
        draw = ImageDraw.Draw(img)
        x, y = int(point[0]), int(point[1])
        # 타겟 박스 + 십자선 그리기
        rx, ry = 68, 28
        for offset in range(3):
            draw.rectangle([x - rx - offset, y - ry - offset, x + rx + offset, y + ry + offset], outline="#ef4444")
        draw.line([x - 16, y, x + 16, y], fill="#ef4444", width=3)
        draw.line([x, y - 16, x, y + 16], fill="#ef4444", width=3)
        draw.ellipse([x - 6, y - 6, x + 6, y + 6], fill="#22c55e", outline="#ffffff", width=2)
    h = int(img.height * (width / img.width))
    img = img.resize((width, h), Image.Resampling.BILINEAR)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=68)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def show_target_overlay(page, point, label: str = "AI Target") -> None:
    """PC 브라우저 화면 위 클릭 좌표에 빨간 점선 조준선과 라벨을 잠깐 표시한다."""
    try:
        page.evaluate(
            """([x, y, label]) => {
                const old = document.getElementById('pyocatch-ai-target');
                if (old) old.remove();
                const box = document.createElement('div');
                box.id = 'pyocatch-ai-target';
                box.style.cssText = [
                    'position:fixed',
                    `left:${x - 68}px`,
                    `top:${y - 28}px`,
                    'width:136px',
                    'height:56px',
                    'border:3px dashed #ef4444',
                    'background:rgba(239,68,68,0.14)',
                    'border-radius:10px',
                    'z-index:999999',
                    'pointer-events:none',
                    'box-shadow:0 0 0 4px rgba(239,68,68,0.22)'
                ].join(';');
                const tag = document.createElement('div');
                tag.textContent = `🤖 ${label} (${x}, ${y})`;
                tag.style.cssText = [
                    'position:absolute',
                    'top:-24px',
                    'left:0',
                    'background:#ef4444',
                    'color:#fff',
                    'font-size:11px',
                    'font-weight:700',
                    'padding:2px 7px',
                    'border-radius:6px',
                    'white-space:nowrap',
                    'font-family:sans-serif'
                ].join(';');
                box.appendChild(tag);
                document.body.appendChild(box);
                setTimeout(() => box.remove(), 900);
            }""",
            [int(point[0]), int(point[1]), label],
        )
        page.wait_for_timeout(350)
    except Exception:
        pass


def navigate_from_portal(page, detector, category_key: str, shuffle_portal: bool = True, on_step=None, show_overlay: bool = True):
    """
    포털 메인 화면에서 시작해 화면 스크린샷만으로 해당 카테고리 타일을 찾아 클릭해 진입한다.
    반환: (진입 성공 여부, 소요시간 초, 클릭 좌표)
    """
    if category_key not in CATEGORY_KR:
        category_key = "TRAIN"

    page.goto(PORTAL_URL)
    page.wait_for_timeout(400)
    if shuffle_portal:
        # 타일 순서가 매번 바뀌어도 시각 인식으로 정확히 찾는지 시연
        page.click("text=[포털] 카테고리 타일 위치 섞기")
        page.wait_for_timeout(300)

    png = page.screenshot()
    if on_step:
        on_step("통합 포털 접속 완료 · 시각 AI 스캔 중", make_preview_data_url(png), "통합 포털 스캔 중")

    started = time.perf_counter()
    point = detector.find_portal_tile(png, category_key)
    if not point:
        return False, time.perf_counter() - started, None

    label = CATEGORY_KR.get(category_key, category_key)
    if on_step:
        on_step(
            f"AI 시각 탐지 → '{label}' 타일 포착 ({point[0]}, {point[1]})",
            make_preview_data_url(png, point),
            f"포털 '{label}' 타일 포착 ({point[0]}, {point[1]})",
        )
    if show_overlay:
        show_target_overlay(page, point, label)

    page.mouse.click(*point)
    page.wait_for_load_state("domcontentloaded")
    elapsed = time.perf_counter() - started
    return True, elapsed, point


def catch_ticket(page, detector, on_step=None, show_overlay: bool = True):
    """예매 화면을 반복 캡처해 예약/예매 버튼이 보이면 클릭. (성공 여부, 반응시간 초, 좌표) 반환."""
    started = time.perf_counter()
    first_scan = True
    while time.perf_counter() - started < WATCH_TIMEOUT_SEC:
        png = page.screenshot()
        if first_scan and on_step:
            on_step("취소표 실시간 감시 화면 스캔 시작", make_preview_data_url(png), "예매 페이지 감시 중")
            first_scan = False
        point = detector.find_button(png)
        if point:
            elapsed = time.perf_counter() - started
            if on_step:
                on_step(
                    f"예매 버튼 포착 ({point[0]}, {point[1]}) · 반응 {elapsed:.2f}초 → 클릭!",
                    make_preview_data_url(png, point),
                    f"예매 버튼 조준 완료 ({point[0]}, {point[1]})",
                )
            if show_overlay:
                show_target_overlay(page, point, "예매 버튼")
            page.mouse.click(*point)
            page.wait_for_timeout(200)
            held = page.is_visible("#holdingOverlay")
            return held, elapsed, point
        time.sleep(POLL_INTERVAL_SEC)
    return False, time.perf_counter() - started, None


# 앱에서 정보를 못 받았을 때(예: PC 단독 시연)에 쓰는 가짜 결제 정보. 키 이름은 서버/앱과 같다.
DEMO_PROFILE = {
    "name": "홍길동",
    "birth": "990101",
    "card_number": "9411000000000000",
    "card_expiry": "12/29",
    "card_pw": "12",
}


def autofill_payment_form(page, profile=None):
    """
    교수님 피드백 반영:
    좌석 선점 직후 결제 입력창에 예매자 이름·생년월일·카드번호·유효기간·비밀번호 앞 2자리를 자동 타이핑한다.
    최종 결제 버튼(#payBtn)은 누르지 않고 사용자의 앱 승인을 기다린다.

    profile: 앱 설정에서 등록한 값. 없으면 DEMO_PROFILE을 쓴다. (카드 정보는 로그에 남기지 않는다)
    """
    if not page.is_visible("#holdingOverlay"):
        return False
    data = profile or DEMO_PROFILE
    # (입력칸 선택자, 넣을 값). 사이트에 해당 칸이 없으면 건너뛰어 사이트마다 폼이 달라도 깨지지 않게 한다.
    fields = [
        ("#payerName", data["name"]),
        ("#payerBirth", data["birth"]),
        ("#cardNumber", data["card_number"]),
        ("#cardExpiry", data["card_expiry"]),
        ("#cardPw", data["card_pw"]),
    ]
    for selector, value in fields:
        if page.locator(selector).count() == 0:
            continue
        page.click(selector)
        page.type(selector, value, delay=20)
    return True


def run_demo(page, detector, category_key: str, shuffle: bool):
    print(f"[agent] 1단계: 포털 접속 -> '{category_key}' ({CATEGORY_KR.get(category_key)}) 타일 시각 탐색")
    nav_ok, nav_sec, nav_pt = navigate_from_portal(page, detector, category_key, shuffle_portal=shuffle)
    print(f"[agent] 포털 타일 클릭 {'성공' if nav_ok else '실패'} | 좌표={nav_pt} | {nav_sec:.3f}s")
    if not nav_ok:
        return False

    page.wait_for_timeout(800)
    print(f"[agent] 2단계: 예매 사이트 취소표 감시 시작 (인식기: {detector.name})")
    page.click("text=취소표 2석 발생시키기")
    if shuffle:
        page.click("text=예매 버튼 위치 무작위 변경")
        page.wait_for_timeout(int(LAYOUT_SETTLE_SEC * 1000))
        print("[agent] 화면 레이아웃 변경 감지 -> 시각 인식으로 버튼 재탐색")

    held, elapsed, point = catch_ticket(page, detector)
    print(f"[agent] 좌석 선점 {'성공' if held else '실패'} | 좌표={point} | 반응 {elapsed:.3f}s")
    if held:
        autofill_payment_form(page)
        print("[agent] 3단계: 결제 카드 정보 자동 입력 완료 (최종 결제는 사용자 앱 승인 대기)")
    try:
        page.wait_for_timeout(5000)
    except PlaywrightError:
        # 시연 결과 확인 후 5초가 지나기 전에 사용자가 창을 닫아도 정상 종료로 처리한다.
        print("[agent] 시연 확인 창이 닫혀 종료합니다.")
    return held


def run_benchmark(page, detector, category_key: str, trials: int):
    """포털 자율 진입 + 레이아웃 셔플 후 예매 버튼 선점까지 전 과정 반복 측정."""
    results = []
    for i in range(1, trials + 1):
        try:
            nav_ok, _, _ = navigate_from_portal(page, detector, category_key, shuffle_portal=True)
            if not nav_ok:
                results.append({"trial": i, "success": False, "seconds": 0.0})
                continue
            page.click("text=취소표 2석 발생시키기")
            page.click("text=예매 버튼 위치 무작위 변경")
            page.wait_for_timeout(int(LAYOUT_SETTLE_SEC * 1000))
            held, elapsed, _ = catch_ticket(page, detector)
            if held:
                autofill_payment_form(page)
        except (PlaywrightError, KeyboardInterrupt) as e:
            print(f"\n[agent] 벤치마크가 {i - 1}회에서 중단되었습니다 ({type(e).__name__}). 지금까지의 결과를 집계합니다.")
            break
        results.append({"trial": i, "success": held, "seconds": round(elapsed, 3)})
        print(f"trial {i:2d}: {'OK ' if held else 'FAIL'} {elapsed:.3f}s")
    if not results:
        return
    ok = [r for r in results if r["success"]]
    summary = {
        "detector": detector.name,
        "category": category_key,
        "trials": len(results),
        "recovery_rate": round(len(ok) / len(results), 3),
        "avg_seconds": round(sum(r["seconds"] for r in ok) / len(ok), 3) if ok else None,
        "targets": {"recovery_rate": ">=0.80", "avg_seconds": "<=0.2 (인식+클릭 구간)"},
    }
    out = Path(__file__).parent / f"benchmark_{detector.name}.json"
    out.write_text(json.dumps({"summary": summary, "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["demo", "benchmark"], default="demo")
    parser.add_argument("--backend", choices=["auto", "color", "gemini"], default="auto")
    parser.add_argument("--category", choices=list(CATEGORY_KR.keys()), default="TRAIN")
    parser.add_argument("--shuffle", action="store_true")
    parser.add_argument("--trials", type=int, default=20)
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()

    detector = make_detector(args.backend)
    print(f"[agent] 사용 인식기: {detector.name}")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=args.headless)
        page = browser.new_page(viewport=VIEWPORT, device_scale_factor=1)
        try:
            if args.mode == "demo":
                run_demo(page, detector, args.category, args.shuffle)
            else:
                run_benchmark(page, detector, args.category, args.trials)
        except (PlaywrightError, KeyboardInterrupt):
            pass
        finally:
            try:
                browser.close()
            except Exception:
                pass


if __name__ == "__main__":
    main()
