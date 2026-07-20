from __future__ import annotations

import math
import time
from dataclasses import dataclass, field


@dataclass
class ProcessedButton:
    x: int
    y: int
    page: int
    timestamp: float
    fingerprint: str | None = None


@dataclass(frozen=True)
class ProcessedMatch:
    record: ProcessedButton
    reason: str
    fingerprint_distance: int | None = None


@dataclass
class AppState:
    like_count: int = 0
    skip_count: int = 0
    no_action_count: int = 0
    scroll_count: int = 0
    detected_more_count: int = 0
    duplicate_count: int = 0
    processed_buttons: list[ProcessedButton] = field(default_factory=list)

    def has_processed(
        self,
        point: tuple[int, int],
        distance: int = 24,
        fingerprint: str | None = None,
        fingerprint_distance: int = 24,
        fingerprint_page_lookback: int = 2,
    ) -> bool:
        return self.find_processed(
            point=point,
            distance=distance,
            fingerprint=fingerprint,
            fingerprint_distance=fingerprint_distance,
            fingerprint_page_lookback=fingerprint_page_lookback,
        ) is not None

    def find_processed(
        self,
        point: tuple[int, int],
        distance: int = 24,
        fingerprint: str | None = None,
        fingerprint_distance: int = 24,
        fingerprint_page_lookback: int = 2,
    ) -> ProcessedMatch | None:
        x, y = point

        # 当前屏幕不会发生滚动，坐标足以标识已经处理过的按钮。这里不比较
        # 指纹，避免同一屏中版式相似的两条朋友圈被误判成同一条。
        for record in reversed(self.processed_buttons):
            if record.page != self.scroll_count:
                continue
            if math.hypot(record.x - x, record.y - y) <= distance:
                return ProcessedMatch(record=record, reason="same_page_position")

        # 指纹只用于识别滚动后仍留在屏幕中的重叠条目。旧实现会把整个运行
        # 期间的所有指纹永久参与比较，历史越长，相似版式误碰撞的概率越高。
        lookback = max(0, int(fingerprint_page_lookback))
        if not fingerprint or lookback == 0:
            return None

        oldest_page = max(0, self.scroll_count - lookback)
        for record in reversed(self.processed_buttons):
            if record.page >= self.scroll_count or record.page < oldest_page:
                continue
            if not record.fingerprint:
                continue
            hamming_distance = self._hamming_distance(fingerprint, record.fingerprint)
            if hamming_distance <= fingerprint_distance:
                return ProcessedMatch(
                    record=record,
                    reason="recent_page_fingerprint",
                    fingerprint_distance=hamming_distance,
                )
        return None

    def mark_processed(self, point: tuple[int, int], fingerprint: str | None = None) -> None:
        x, y = point
        self.processed_buttons.append(
            ProcessedButton(
                x=int(x),
                y=int(y),
                page=self.scroll_count,
                timestamp=time.time(),
                fingerprint=fingerprint,
            )
        )

    def mark_duplicate(self) -> None:
        self.duplicate_count += 1

    def mark_like(self) -> None:
        self.like_count += 1

    def mark_skip(self) -> None:
        self.skip_count += 1

    def mark_no_action(self) -> None:
        self.no_action_count += 1

    def mark_scroll(self, fingerprint_page_lookback: int = 2) -> None:
        self.scroll_count += 1
        self.prune_processed(fingerprint_page_lookback)

    def prune_processed(self, fingerprint_page_lookback: int = 2) -> None:
        """只保留去除相邻滚动页重叠所需的短期记录。"""
        lookback = max(0, int(fingerprint_page_lookback))
        oldest_page = max(0, self.scroll_count - lookback)
        self.processed_buttons = [
            record for record in self.processed_buttons if record.page >= oldest_page
        ]

    def summary(self) -> str:
        return (
            f"识别更多按钮 {self.detected_more_count} 个，"
            f"已点赞 {self.like_count} 个，"
            f"已跳过 {self.skip_count} 个，"
            f"重复跳过 {self.duplicate_count} 个，"
            f"未识别菜单动作 {self.no_action_count} 个，"
            f"滚动 {self.scroll_count} 次。"
        )

    @staticmethod
    def _hamming_distance(left: str, right: str) -> int:
        if len(left) != len(right):
            return max(len(left), len(right))
        return sum(1 for left_char, right_char in zip(left, right) if left_char != right_char)
