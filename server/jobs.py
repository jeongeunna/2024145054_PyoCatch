"""
jobs.py
'취소표 감시 작업'을 백그라운드 스레드로 실행하고 상태를 관리한다.

동작 순서:
1. 통합 포털(mock_portal.html) 접속 -> 1단계 딥러닝이 분류한 category_key 타일을 시각 인식해 클릭 진입
2. 예매 사이트에서 취소표 발생 감지 및 버튼 시각 인식 클릭(선점)
3. 결제 입력창(카드번호·유효기간·비밀번호) 자동 타이핑 후 대기
4. 사용자가 스마트폰 앱에서 '결제 승인하기'를 누르면 브라우저의 최종 결제 버튼(#payBtn)을 클릭해 완료 처리
"""
import sys
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "phase3"))

from playwright.sync_api import Error as PlaywrightError  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from agent import (  # noqa: E402
    LAYOUT_SETTLE_SEC,
    VIEWPORT,
    autofill_payment_form,
    catch_ticket,
    make_preview_data_url,
    navigate_from_portal,
)
from detector import make_detector  # noqa: E402

HOLD_SECONDS = 300  # 가상 사이트의 5분 임시 선점과 동일
KST = timezone(timedelta(hours=9))


class JobStore:
    def __init__(self):
        self._jobs = {}
        self._lock = threading.Lock()

    def create(self, condition: dict, backend: str, shuffle: bool, delay_sec: float, headless: bool,
               payment: dict = None) -> dict:
        job = {
            "id": uuid.uuid4().hex[:8],
            "status": "watching",  # watching -> held -> paid | failed
            "condition": condition,
            "message": "포털에서 예매 사이트를 찾아 접속 중...",
            "logs": [{"time": datetime.now(KST).strftime("%H:%M:%S"), "text": "예매 에이전트 작업 생성"}],
            "preview_image": None,
            "preview_caption": "",
            "reaction_sec": None,
            "hold_expires_at": None,
        }
        with self._lock:
            self._jobs[job["id"]] = job
        threading.Thread(
            target=self._run, args=(job["id"], backend, shuffle, delay_sec, headless, payment), daemon=True
        ).start()
        return job

    def get(self, job_id: str):
        with self._lock:
            return self._jobs.get(job_id)

    def is_cancelled(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            return bool(job and job["status"] == "cancelled")

    def _update(self, job_id: str, **fields):
        with self._lock:
            job = self._jobs.get(job_id)
            # 이미 취소된 작업은 백그라운드 스레드가 상태를 덮어쓰지 못하도록 보호(Race Condition 방지)
            if not job or job["status"] == "cancelled":
                return
            job.update(fields)

    def _add_log(self, job_id: str, text: str, preview_image: str = None, preview_caption: str = None):
        """AI의 단계별 행동 로그와 실시간 시선 스크린샷을 안전하게 기록한다."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job["status"] == "cancelled":
                return
            ts = datetime.now(KST).strftime("%H:%M:%S")
            logs = job.setdefault("logs", [])
            logs.append({"time": ts, "text": text})
            if len(logs) > 12:
                del logs[:-12]
            job["message"] = text
            if preview_image:
                job["preview_image"] = preview_image
            if preview_caption is not None:
                job["preview_caption"] = preview_caption

    def cancel(self, job_id: str):
        """사용자가 예매 탐색 중 또는 결제 대기 중 취소했을 때 호출됨."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None, "작업을 찾을 수 없습니다."
            if job["status"] == "paid":
                return None, "이미 결제가 완료된 예매는 취소할 수 없습니다."
            if job["status"] in ("watching", "held"):
                job["status"] = "cancelled"
                job["hold_expires_at"] = None
                job["message"] = "사용자가 예매를 취소했습니다."
            return dict(job), None

    def pay(self, job_id: str):
        """사용자가 앱에서 직접 승인했을 때만 호출됨."""
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None, "작업을 찾을 수 없습니다."
            if job["status"] != "held":
                return None, f"결제할 수 없는 상태입니다: {job['status']}"
            if time.time() > job["hold_expires_at"]:
                job["status"] = "failed"
                job["message"] = "선점 시간(5분)이 만료되었습니다."
                return None, job["message"]
            job["status"] = "paid"
            job["message"] = "결제 완료"
            return job, None

    def _run(self, job_id, backend, shuffle, delay_sec, headless, payment=None):
        try:
            detector = make_detector(backend)
            category_key = self.get(job_id)["condition"].get("category_key", "TRAIN")
            if category_key == "GENERAL":
                category_key = "TRAIN"

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=headless)
                page = browser.new_page(viewport=VIEWPORT, device_scale_factor=1)

                def on_step(msg: str, preview: str = None, caption: str = None):
                    self._add_log(job_id, msg, preview_image=preview, preview_caption=caption)

                # 1단계: 포털에서 해당 카테고리 타일을 시각 인식으로 찾아 클릭해 진입
                nav_ok, _, _ = navigate_from_portal(
                    page, detector, category_key, shuffle_portal=shuffle, on_step=on_step, show_overlay=True
                )
                if not nav_ok:
                    self._add_log(job_id, "포털에서 카테고리 타일을 찾지 못했습니다.")
                    self._update(job_id, status="failed")
                    browser.close()
                    return

                cond = self.get(job_id)["condition"]
                event_date = cond.get("event_date")
                if category_key == "TRAIN" and (cond.get("dep_station") or cond.get("arr_station") or cond.get("dep_time") or event_date):
                    page.wait_for_load_state("domcontentloaded")
                    page.wait_for_selector("#depStation", timeout=5000)
                    pax_label = "성인 1명" if cond.get("party_size") == "1인석" else "성인 2명"
                    page.evaluate(
                        "([d, a, p, t, dt]) => window.setDynamicRoute && window.setDynamicRoute(d, a, p, t, dt)",
                        [cond.get("dep_station"), cond.get("arr_station"), pax_label, cond.get("dep_time"), event_date],
                    )
                    dep_disp = cond.get("dep_station") or "서울"
                    arr_disp = cond.get("arr_station") or "부산"
                    time_disp = f" · {cond['dep_time']}" if cond.get("dep_time") else ""
                    self._add_log(job_id, f"동적 노선 자동 세팅 ({dep_disp} → {arr_disp}, {pax_label}{time_disp})")
                elif category_key != "TRAIN" and event_date:
                    page.wait_for_load_state("domcontentloaded")
                    page.wait_for_selector("#dates", timeout=5000)
                    page.evaluate(
                        "(dt) => window.setDynamicEventDate && window.setDynamicEventDate(dt)",
                        event_date,
                    )

                self._add_log(job_id, "예매 사이트 진입 완료 · 취소표 감시 중...")
                time.sleep(delay_sec)

                # 2단계: 취소표 발생 및 화면 레이아웃 변경 후 시각 인식으로 선점
                page.click("text=취소표 2석 발생시키기")
                if shuffle:
                    page.click("text=예매 버튼 위치 무작위 변경")
                    page.wait_for_timeout(int(LAYOUT_SETTLE_SEC * 1000))
                if self.is_cancelled(job_id):
                    browser.close()
                    return

                held, elapsed, _ = catch_ticket(page, detector, on_step=on_step, show_overlay=True)

                if self.is_cancelled(job_id):
                    browser.close()
                    return

                if held:
                    # 3단계: 결제 카드 정보(카드번호/유효기간/비밀번호) 자동 타이핑
                    autofill_payment_form(page, payment)
                    filled_preview = make_preview_data_url(page.screenshot())
                    self._add_log(
                        job_id,
                        f"PyoPass 카드 정보 자동 입력 완료 · 승인 대기 중",
                        preview_image=filled_preview,
                        preview_caption="결제 정보 자동 입력 완료 화면",
                    )
                    expires_at = time.time() + HOLD_SECONDS
                    self._update(
                        job_id,
                        status="held",
                        reaction_sec=round(elapsed, 3),
                        hold_expires_at=expires_at,
                        message="좌석 선점 및 카드 정보 자동 입력 완료! 앱에서 결제를 승인하세요.",
                    )
                    # 4단계: 사용자가 스마트폰 앱에서 결제를 승인하거나 취소할 때까지 대기
                    while time.time() < expires_at:
                        cur_status = self.get(job_id)["status"]
                        if cur_status == "paid":
                            page.click("#payBtn")
                            page.wait_for_timeout(3000)
                            break
                        if cur_status == "cancelled":
                            # 선점 해제 및 좀비 브라우저 즉시 종료
                            break
                        page.wait_for_timeout(200)
                    else:
                        # 5분(HOLD_SECONDS) 동안 승인 없이 만료된 경우 앱 화면도 자동 종료되도록 상태 갱신
                        if self.get(job_id)["status"] == "held":
                            self._add_log(job_id, "선점 시간(5분)이 만료되어 좌석이 자동 반납되었습니다.")
                            self._update(
                                job_id,
                                status="failed",
                                hold_expires_at=None,
                                message="선점 시간(5분)이 만료되었습니다.",
                            )
                else:
                    self._update(job_id, status="failed", message="좌석 선점에 실패했습니다.")
                browser.close()
        except (PlaywrightError, RuntimeError, ValueError) as e:
            if self.get(job_id)["status"] == "watching":
                self._update(job_id, status="failed", message=f"에이전트 오류: {e}")
