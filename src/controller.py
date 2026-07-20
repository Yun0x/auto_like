from __future__ import annotations

import logging
import random
import time
from typing import Any


class Controller:
    def __init__(self, config: dict[str, Any], logger: logging.Logger) -> None:
        self.config = config
        self.logger = logger
        self.dry_run = bool(config.get("dry_run", True))
        self.random_delay_min = float(config.get("random_delay_min", 0.6))
        self.random_delay_max = float(config.get("random_delay_max", 1.8))
        self.after_click_delay = float(config.get("after_click_delay", 0.25))
        self.scroll_amount = int(config.get("scroll_amount", -650))
        self.scroll_mode = str(config.get("scroll_mode", "pagedown")).lower()
        self.page_down_presses = int(config.get("page_down_presses", 1))
        self.stop_hotkey = str(config.get("stop_hotkey", "esc"))

        import pyautogui

        pyautogui.FAILSAFE = True
        self.pyautogui = pyautogui

        try:
            import keyboard
        except Exception as exc:
            self.logger.warning("keyboard 模块不可用，ESC 停止检测可能失效：%s", exc)
            self.keyboard = None
        else:
            self.keyboard = keyboard

    def click(self, position: tuple[int, int], label: str = "目标") -> None:
        x, y = position
        if self.dry_run:
            self.logger.info("[dry_run] 将点击 %s：(%s, %s)", label, x, y)
            return

        jitter_x = random.randint(-2, 2)
        jitter_y = random.randint(-2, 2)
        target_x = x + jitter_x
        target_y = y + jitter_y
        self.pyautogui.moveTo(target_x, target_y, duration=random.uniform(0.08, 0.22))
        self.wait_random()
        self.pyautogui.click(target_x, target_y)
        self.logger.info("已点击 %s：(%s, %s)", label, target_x, target_y)

    def scroll(
        self,
        amount: int | None = None,
        position: tuple[int, int] | None = None,
    ) -> None:
        amount = self.scroll_amount if amount is None else amount
        if self.dry_run:
            self.logger.info(
                "[dry_run] 将滚动：mode=%s amount=%s position=%s",
                self.scroll_mode,
                amount,
                position,
            )
            return

        # pyautogui 的滚轮事件发送给鼠标所在窗口。操作完弹层后鼠标可能停在
        # 窗口边缘或空白区，先移回朋友圈内容区可避免滚动偶发失效。
        if position is not None:
            self.pyautogui.moveTo(*position, duration=random.uniform(0.08, 0.18))
        self.wait_random()
        if self.scroll_mode in {"pagedown", "page_down", "page"}:
            presses = max(1, self.page_down_presses)
            for _ in range(presses):
                self.pyautogui.press("pagedown")
                time.sleep(0.08)
            self.logger.info("已按 PageDown 滚动整页：%s 次", presses)
            return

        self.pyautogui.scroll(amount)
        self.logger.info("已滚轮滚动：%s", amount)

    def press_key(self, key: str, label: str = "") -> None:
        if self.dry_run:
            self.logger.info("[dry_run] 将按键：%s %s", key, label)
            return

        self.pyautogui.press(key)
        if label:
            self.logger.debug("已按键 %s：%s", key, label)

    def wait_random(self) -> None:
        delay_min = min(self.random_delay_min, self.random_delay_max)
        delay_max = max(self.random_delay_min, self.random_delay_max)
        time.sleep(random.uniform(delay_min, delay_max))

    def wait_after_click(self) -> None:
        time.sleep(max(0.0, self.after_click_delay))

    def stop_requested(self) -> bool:
        if self.keyboard is None:
            return False
        try:
            return bool(self.keyboard.is_pressed(self.stop_hotkey))
        except Exception as exc:
            self.logger.debug("检测停止热键失败：%s", exc)
            return False
