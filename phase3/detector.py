"""
detector.py
스크린샷에서 (1) 포털의 카테고리 타일 좌표와 (2) 예매 페이지의 '예매 버튼' 좌표를 찾는 시각 인식기 모음 (Phase 3).

왜 백엔드를 2개로 나눴나?
- GeminiDetector: 진짜 VLM. API 키가 있을 때 사용 (최종 발표용).
- ColorBlobDetector: API 키/대용량 모델 없이 동작하는 픽셀 기반 대체 인식기.
  둘 다 'HTML 태그나 하드코딩 URL이 아니라 화면 스크린샷 이미지만 보고' 좌표를 찾는다는 점은 동일하며,
  같은 인터페이스(find_portal_tile, find_button)를 쓰므로 에이전트 코드를 바꾸지 않고 교체 가능.
"""
import base64
import io
import json
import os
import time
from pathlib import Path
from typing import Optional, Tuple

import numpy as np
import requests
import torch
from PIL import Image

from vision_model import CROP_SIZE, INPUT_SIZE, TARGET_MAP, LocalGroundingNet, PortalTileCNN

Point = Tuple[int, int]
ROOT_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
KEY_PLACEHOLDER = "본인키"


def load_root_env(env_path: Path = ROOT_ENV_PATH) -> None:
    """프로젝트 루트(.env)의 KEY=VALUE를 os.environ에 채운다. python-dotenv 없이 동작하도록 직접 파싱."""
    if not env_path.exists():
        return
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1]
        if key:
            # 터미널에서 직접 넘긴 환경변수가 .env보다 우선하도록 setdefault 사용
            os.environ.setdefault(key, val)


# 모듈 import 시 루트 .env를 바로 읽어 CLI·서버 양쪽에서 동일하게 적용한다.
load_root_env()

# 카테고리 키 -> 한글 설명 (VLM 프롬프트용)
CATEGORY_KR = {
    "TRAIN": "기차 · KTX 열차 승차권 예매",
    "BASEBALL": "프로야구 · 스포츠 티켓",
    "CONCERT": "콘서트 · 페스티벌",
    "MUSICAL": "뮤지컬 · 대학로 연극",
    "POPUP": "팝업스토어 · 전시회",
    "CAMPING": "캠핑장 · 자연휴양림",
}


class ColorBlobDetector:
    """
    화면 스크린샷의 픽셀 색상 군집을 분석해 타겟 좌표를 반환한다.
    - find_portal_tile: 포털 화면(mock_portal.html)에서 카테고리별 배지 색상을 찾아 중심 좌표 반환
    - find_button     : 예매 화면에서 예약/예매 버튼 색상(파랑/빨강/보라/초록)을 찾아 중심 좌표 반환
    """

    # mock_portal.html의 6대 카테고리 타일 배지 색상 (RGB)
    PORTAL_TILE_COLORS = {
        "TRAIN": (12, 77, 162),     # #0C4DA2
        "BASEBALL": (22, 163, 74),  # #16A34A
        "CONCERT": (225, 29, 116),  # #E11D74
        "MUSICAL": (124, 58, 237),  # #7C3AED
        "POPUP": (234, 88, 12),     # #EA580C
        "CAMPING": (13, 148, 136),  # #0D9488
    }

    # mock_site.html / mock_ticket_site.html의 예매 버튼이 취할 수 있는 배경색 (RGB)
    BUTTON_COLORS = [(37, 99, 235), (220, 38, 38), (124, 58, 237), (5, 150, 105)]
    TOLERANCE = 12
    MIN_PIXELS = 2000  # 작은 아이콘/텍스트를 버튼으로 오인하지 않기 위한 하한
    BOTTOM_REMOTE_HEIGHT = 60  # 화면 하단 시연 리모컨 바 영역 제외

    name = "color-blob"

    def find_portal_tile(self, png_bytes: bytes, category_key: str) -> Optional[Point]:
        """포털 메인 화면 스크린샷에서 해당 카테고리 타일의 좌표를 시각적으로 찾는다."""
        target_rgb = self.PORTAL_TILE_COLORS.get(category_key, self.PORTAL_TILE_COLORS["TRAIN"])
        img = np.array(Image.open(io.BytesIO(png_bytes)).convert("RGB")).astype(int)
        mask = (np.abs(img - np.array(target_rgb)) <= self.TOLERANCE).all(axis=2)
        mask[-self.BOTTOM_REMOTE_HEIGHT :, :] = False

        ys, xs = np.nonzero(mask)
        if len(xs) < self.MIN_PIXELS:
            return None
        return int(xs.mean()), int(ys.mean())

    def find_button(self, png_bytes: bytes) -> Optional[Point]:
        """예매 화면 스크린샷에서 활성화된 예약/예매 버튼의 중심 좌표를 찾는다."""
        img = np.array(Image.open(io.BytesIO(png_bytes)).convert("RGB")).astype(int)
        mask = np.zeros(img.shape[:2], dtype=bool)
        for color in self.BUTTON_COLORS:
            mask |= (np.abs(img - np.array(color)) <= self.TOLERANCE).all(axis=2)
        mask[-self.BOTTOM_REMOTE_HEIGHT :, :] = False

        ys, xs = np.nonzero(mask)
        if len(xs) < self.MIN_PIXELS:
            return None  # 버튼이 아직 화면에 없음 (매진 상태)
        return int(xs.mean()), int(ys.mean())


class GeminiDetector:
    """Gemini Vision API로 포털 타일 및 예매 버튼 위치를 질의. 키는 환경변수 GEMINI_API_KEY에서만 읽는다."""

    name = "gemini-vlm"
    BUTTON_PROMPT = (
        "이 웹 화면 스크린샷에서 취소표를 예매/선점하는 선명한 색상(파랑/빨강/보라/초록)의 "
        "'예매/예약/좌석 선택' 버튼이 보이면 그 버튼 사각형의 정확한 정중앙 좌표를 "
        "이미지 가로/세로 각각 0~1000 범위로 정규화해서 "
        'JSON {"found": true, "x": 정수, "y": 정수} 로만 답하라. '
        '회색 매진 텍스트, 상단 조회하기 버튼, 화면 하단의 시연 리모컨 바 버튼은 제외하고 없으면 {"found": false}.'
    )

    def __init__(self, model: str = None):
        load_root_env()
        self.api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not self.api_key or self.api_key == KEY_PLACEHOLDER:
            raise RuntimeError(
                "GEMINI_API_KEY가 비어 있거나 기본값('본인키') 상태입니다. "
                "프로젝트 루트 .env 파일에 Google AI Studio API 키를 입력해 주세요."
            )
        self.model = (model or os.environ.get("GEMINI_MODEL") or "gemini-2.5-flash").strip()

    def _query_point(self, png_bytes: bytes, prompt: str) -> Optional[Point]:
        width, height = Image.open(io.BytesIO(png_bytes)).size
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        body = {
            "contents": [{"parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(png_bytes).decode()}},
            ]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
        }
        for attempt in range(2):
            try:
                resp = requests.post(url, params={"key": self.api_key}, json=body, timeout=20)
                if not resp.ok:
                    # 예외 객체 문자열에 ?key=... URL이 포함될 수 있어 상태코드와 응답 본문만 출력한다.
                    print(f"[gemini] API 오류 ({resp.status_code}, model={self.model}, attempt={attempt + 1}): {resp.text[:300]}")
                    if resp.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                        time.sleep(0.8)
                        continue
                    return None
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                if text.startswith("```"):
                    text = text.strip("`").removeprefix("json").strip()
                data = json.loads(text)
            except requests.RequestException as e:
                print(f"[gemini] 네트워크 오류 (attempt={attempt + 1}): {type(e).__name__}")
                if attempt == 0:
                    time.sleep(0.8)
                    continue
                return None
            except (KeyError, IndexError, json.JSONDecodeError) as e:
                print(f"[gemini] 응답 파싱 실패 (attempt={attempt + 1}): {e}")
                if attempt == 0:
                    time.sleep(0.5)
                    continue
                return None
            if not data.get("found"):
                if attempt == 0:
                    time.sleep(0.5)
                    continue
                return None
            return int(data["x"] / 1000 * width), int(data["y"] / 1000 * height)
        return None

    def find_portal_tile(self, png_bytes: bytes, category_key: str) -> Optional[Point]:
        desc = CATEGORY_KR.get(category_key, "기차 · KTX")
        prompt = (
            f"이 포털 웹 화면 스크린샷에서 '{desc}' 카테고리에 해당하는 카드/타일의 중심 좌표를 "
            "이미지 가로/세로 각각 0~1000 범위로 정규화해서 "
            'JSON {"found": true, "x": 정수, "y": 정수} 로만 답하라. '
            "화면 하단의 시연 리모컨 바 영역은 제외한다."
        )
        return self._query_point(png_bytes, prompt)

    def find_button(self, png_bytes: bytes) -> Optional[Point]:
        return self._query_point(png_bytes, self.BUTTON_PROMPT)


class LocalVisionDetector:
    """
    자체 학습한 초경량 비전 딥러닝 모델 2종(PortalTileCNN + LocalGroundingNet)으로
    외부 API 없이 로컬에서 초고속(약 3ms)으로 포털 타일과 예매 버튼 좌표를 찾는다.
    """

    name = "local-vision"
    # mock_portal.html 3x2 타일 그리드 실제 창(스크롤바 포함) 기준 카드 영역 (1280x800)
    PORTAL_SLOTS = [
        (87, 288, 440, 476), (456, 288, 809, 476), (825, 288, 1179, 476),
        (87, 492, 440, 681), (456, 492, 809, 681), (825, 492, 1179, 681),
    ]

    def __init__(self):
        base = Path(__file__).resolve().parent
        btn_path = base / "vision_model.pt"
        portal_path = base / "portal_model.pt"
        if not btn_path.exists() or not portal_path.exists():
            raise FileNotFoundError("vision_model.pt 또는 portal_model.pt가 없습니다. 먼저 `python phase3/train_vision.py`를 실행하세요.")

        self.btn_model = LocalGroundingNet()
        self.btn_model.load_state_dict(torch.load(btn_path, map_location="cpu"))
        self.btn_model.eval()

        self.portal_model = PortalTileCNN()
        self.portal_model.load_state_dict(torch.load(portal_path, map_location="cpu"))
        self.portal_model.eval()

    @torch.no_grad()
    def find_portal_tile(self, png_bytes: bytes, category_key: str) -> Optional[Point]:
        target_id = TARGET_MAP.get(category_key, 0)
        img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
        w, h = img.size
        sx, sy = w / 1280.0, h / 800.0

        crops = []
        centers = []
        for x1, y1, x2, y2 in self.PORTAL_SLOTS:
            bx1, by1, bx2, by2 = int(x1 * sx), int(y1 * sy), int(x2 * sx), int(y2 * sy)
            crop = img.crop((bx1, by1, bx2, by2)).resize(CROP_SIZE, Image.Resampling.BILINEAR)
            arr = np.transpose(np.asarray(crop, dtype=np.float32) / 255.0, (2, 0, 1))
            crops.append(arr)
            centers.append(((bx1 + bx2) // 2, (by1 + by2) // 2))

        batch = torch.from_numpy(np.stack(crops))
        probs = torch.softmax(self.portal_model(batch), dim=1)[:, target_id]
        best_idx = int(probs.argmax())
        return centers[best_idx]

    @torch.no_grad()
    def find_button(self, png_bytes: bytes) -> Optional[Point]:
        img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
        w, h = img.size
        resized = img.resize(INPUT_SIZE, Image.Resampling.BILINEAR)
        arr = np.transpose(np.asarray(resized, dtype=np.float32) / 255.0, (2, 0, 1))
        tensor = torch.from_numpy(arr).unsqueeze(0)
        tid = torch.tensor([TARGET_MAP["RESERVE_BTN"]], dtype=torch.long)
        cx, cy = self.btn_model(tensor, tid)[0].tolist()
        return int(cx * w), int(cy * h)


def resolve_backend(backend: str = "auto") -> str:
    """'auto'면 .env의 LLM_PROVIDER를 따라가고, 명시된 값('color'|'gemini'|'local')이면 그대로 쓴다."""
    load_root_env()
    if backend in ("color", "gemini", "local"):
        return backend
    if backend in ("auto", "", None):
        provider = os.environ.get("LLM_PROVIDER", "color").strip().lower()
        if provider in ("gemini", "google"):
            return "gemini"
        if provider in ("color", "local"):
            return provider
        raise ValueError(f"알 수 없는 LLM_PROVIDER: {provider} (gemini | local | color)")
    raise ValueError(f"알 수 없는 backend: {backend} (auto | gemini | local | color)")


def make_detector(backend: str = "auto"):
    resolved = resolve_backend(backend)
    if resolved == "gemini":
        return GeminiDetector()
    if resolved == "local":
        return LocalVisionDetector()
    return ColorBlobDetector()
