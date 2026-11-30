"""
vision_model.py
자체 학습 초경량 비전 모델 2종:
  1) LocalGroundingNet: 예매 페이지 전체 스크린샷(320x200)에서 CoordConv + Spatial Softmax로
     예매 버튼(#reserveBtn)의 중심 좌표 (cx, cy)를 정밀하게 예측한다.
  2) PortalTileCNN: 포털 화면의 각 타일 고해상도 크롭(160x96)을 보고 6개 카테고리
     (TRAIN, BASEBALL, CONCERT, MUSICAL, POPUP, CAMPING) 중 무엇인지 분류한다.
"""
import torch
import torch.nn as nn
import torch.nn.functional as F

TARGET_MAP = {
    "TRAIN": 0,
    "BASEBALL": 1,
    "CONCERT": 2,
    "MUSICAL": 3,
    "POPUP": 4,
    "CAMPING": 5,
    "RESERVE_BTN": 6,
}
INPUT_SIZE = (320, 200)  # 예매 버튼 탐지용 전체 화면 (width, height)
CROP_SIZE = (160, 96)    # 포털 타일 분류용 고해상도 크롭 (width, height)


class LocalGroundingNet(nn.Module):
    """CoordConv + Spatial Softmax Heatmap 기반 예매 버튼 좌표 예측 모델."""

    def __init__(self, num_targets: int = 7):
        super().__init__()
        self.target_emb = nn.Embedding(num_targets, 32)
        self.encoder = nn.Sequential(
            nn.Conv2d(5, 24, kernel_size=3, stride=2, padding=1),   # 100x160
            nn.BatchNorm2d(24),
            nn.ReLU(inplace=True),
            nn.Conv2d(24, 48, kernel_size=3, stride=2, padding=1),  # 50x80
            nn.BatchNorm2d(48),
            nn.ReLU(inplace=True),
            nn.Conv2d(48, 64, kernel_size=3, stride=2, padding=1),  # 25x40
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.Conv2d(64, 64, kernel_size=3, stride=1, padding=1),  # 25x40
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
        )
        self.film_gamma = nn.Linear(32, 64)
        self.film_beta = nn.Linear(32, 64)
        self.heatmap_head = nn.Sequential(
            nn.Conv2d(64, 32, kernel_size=3, padding=1),
            nn.ReLU(inplace=True),
            nn.Conv2d(32, 1, kernel_size=1),
        )

    @staticmethod
    def _add_coords(x: torch.Tensor) -> torch.Tensor:
        b, _, h, w = x.shape
        xs = torch.linspace(-1.0, 1.0, w, device=x.device).view(1, 1, 1, w).expand(b, 1, h, w)
        ys = torch.linspace(-1.0, 1.0, h, device=x.device).view(1, 1, h, 1).expand(b, 1, h, w)
        return torch.cat([x, xs, ys], dim=1)

    def forward(self, img: torch.Tensor, target_id: torch.Tensor) -> torch.Tensor:
        feat = self.encoder(self._add_coords(img))
        emb = self.target_emb(target_id)
        gamma = self.film_gamma(emb).unsqueeze(-1).unsqueeze(-1)
        beta = self.film_beta(emb).unsqueeze(-1).unsqueeze(-1)
        feat = F.relu(feat * (1.0 + gamma) + beta)

        logits = self.heatmap_head(feat)
        b, _, h, w = logits.shape
        probs = F.softmax(logits.view(b, -1), dim=-1).view(b, h, w)

        xs = (torch.arange(w, device=img.device, dtype=img.dtype) + 0.5) / w
        ys = (torch.arange(h, device=img.device, dtype=img.dtype) + 0.5) / h
        cx = (probs.sum(dim=1) * xs).sum(dim=-1)
        cy = (probs.sum(dim=2) * ys).sum(dim=-1)
        return torch.stack([cx, cy], dim=-1)


class PortalTileCNN(nn.Module):
    """선명한 포털 타일 크롭(160x96)을 보고 6개 카테고리 중 하나를 분류하는 초경량 CNN."""

    def __init__(self, num_classes: int = 6):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(3, 24, kernel_size=3, stride=2, padding=1),   # 48x80
            nn.BatchNorm2d(24),
            nn.ReLU(inplace=True),
            nn.Conv2d(24, 48, kernel_size=3, stride=2, padding=1),  # 24x40
            nn.BatchNorm2d(48),
            nn.ReLU(inplace=True),
            nn.Conv2d(48, 64, kernel_size=3, stride=2, padding=1),  # 12x20
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.AdaptiveAvgPool2d((1, 1)),
            nn.Flatten(),
            nn.Linear(64, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)
