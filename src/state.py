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
        fingerprint_distance: int = 40,
    ) -> bool:
        x, y = point
        for record in self.processed_buttons:
            if fingerprint and record.fingerprint:
                if self._hamming_distance(fingerprint, record.fingerprint) <= fingerprint_distance:
                    return True
            if record.page == self.scroll_count and math.hypot(record.x - x, record.y - y) <= distance:
                return True
        return False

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

    def mark_scroll(self) -> None:
        self.scroll_count += 1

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
