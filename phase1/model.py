"""
model.py
멀티태스크 char-CNN 모델 정의 (Phase 1 카테고리 확장 버전).
공유 문자 임베딩 + 다중 커널 CNN 인코더 위에 4개의 독립 분류 헤드를 둔다:
1. category : 7개 클래스 (0=기차, 1=야구, 2=콘서트, 3=뮤지컬, 4=팝업, 5=캠핑, 6=일반)
2. kind     : 2개 클래스 (0=고정/busy, 1=여가/leisure)
3. pax      : 2개 클래스 (0=1인석, 1=2인 이상 연석)
4. flex     : 2개 클래스 (0=스왑불가, 1=스왑가능)
"""
import torch
import torch.nn as nn

# 제목, 장소(@ 위치), 메모를 합쳐도 뒷부분이 잘리지 않도록 길이 확보
MAX_LEN = 80


def encode(text, vocab, max_len=MAX_LEN):
    ids = [vocab.get(c, 1) for c in text[:max_len]]
    return ids + [0] * (max_len - len(ids))


class MultiTaskCharCNN(nn.Module):
    def __init__(self, vocab_size, embed_dim=48, channels=64, kernel_sizes=(2, 3, 4, 5)):
        super().__init__()
        self.embed = nn.Embedding(vocab_size, embed_dim, padding_idx=0)
        self.convs = nn.ModuleList(nn.Conv1d(embed_dim, channels, k) for k in kernel_sizes)
        self.dropout = nn.Dropout(0.3)
        feat = channels * len(kernel_sizes)

        # 4개 과제별 독립 헤드
        self.head_cat = nn.Linear(feat, 7)   # 7대 카테고리 분류
        self.head_kind = nn.Linear(feat, 2)  # 여가 vs 고정
        self.head_pax = nn.Linear(feat, 2)   # 1인 vs 2인
        self.head_flex = nn.Linear(feat, 2)  # 변경 불가 vs 스왑 가능

    def forward(self, x):
        e = self.embed(x).transpose(1, 2)  # (B, E, L)
        feats = [torch.relu(conv(e)).max(dim=2).values for conv in self.convs]
        h = self.dropout(torch.cat(feats, dim=1))
        return [
            self.head_cat(h),
            self.head_kind(h),
            self.head_pax(h),
            self.head_flex(h),
        ]
