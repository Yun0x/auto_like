from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .controller import Controller
from .screenshot import Screenshotter
from .state import AppState
from .vision import Match, Vision
from .window import WeChatWindowManager, WindowRect


class WeChatMomentsAutoLikeApp:
    def __init__(self, config: dict[str, Any], project_root: Path, logger: logging.Logger) -> None:
        self.config = config
        self.project_root = project_root
        self.logger = logger

        self.app_config = config.get("app", {})
        self.vision_config = config.get("vision", {})
        self.template_config = config.get("templates", {})
        self.template_scales = self.vision_config.get("template_scales", [0.5, 0.75, 1.0, 1.25])
        self.fingerprint_distance = int(self.vision_config.get("fingerprint_distance", 40))

        self.window_manager = WeChatWindowManager(config.get("window", {}), logger)
        self.screenshotter = Screenshotter(logger=logger, logs_dir=project_root / "logs")
        self.vision = Vision(logger)
        self.controller = Controller(self.app_config, logger)
        self.state = AppState()

    def run(self) -> None:
        max_likes = int(self.app_config.get("max_likes", 20))
        max_scroll_pages = int(self.app_config.get("max_scroll_pages", 10))
        dry_run = bool(self.app_config.get("dry_run", True))

        self.logger.info(
            "程序启动：dry_run=%s，max_likes=%s，max_scroll_pages=%s，ESC 可停止。",
            dry_run,
            max_likes,
            max_scroll_pages,
        )
        if dry_run:
            self.logger.warning("当前为 dry_run 模式：只识别当前可见区域，不点击、不滚动。")

        window = self.window_manager.find_and_activate()

        try:
            while self.state.like_count < max_likes and self.state.scroll_count <= max_scroll_pages:
                if self.controller.stop_requested():
                    self.logger.info("检测到停止热键，准备退出。")
                    break

                try:
                    rect = self.window_manager.get_rect(window.handle)
                    image, array = self.screenshotter.capture_window(rect)
                except Exception as exc:
                    self.logger.warning("获取微信窗口截图失败，尝试重新查找窗口：%s", exc)
                    window = self.window_manager.find_and_activate()
                    rect = self.window_manager.get_rect(window.handle)
                    image, array = self.screenshotter.capture_window(rect)

                more_buttons = self._find_more_buttons(array)
                new_buttons: list[tuple[Match, str]] = []
                for match in more_buttons:
                    fingerprint = self._make_moment_fingerprint(array, match)
                    if self.state.has_processed(
                        match.center,
                        fingerprint=fingerprint,
                        fingerprint_distance=self.fingerprint_distance,
                    ):
                        self.state.mark_duplicate()
                        self.logger.info("跳过已处理的重叠朋友圈：窗口坐标=%s", match.center)
                        continue
                    new_buttons.append((match, fingerprint))

                self.state.detected_more_count += len(new_buttons)
                self.logger.info(
                    "第 %s 页可见区域识别到 %s 个更多按钮，其中 %s 个未处理。",
                    self.state.scroll_count + 1,
                    len(more_buttons),
                    len(new_buttons),
                )

                if dry_run:
                    if not more_buttons:
                        self.screenshotter.save_debug_image(image, prefix="dry_run_no_more")
                    self._log_dry_run_matches(more_buttons, rect)
                    break

                if new_buttons:
                    match, fingerprint = new_buttons[0]
                    center = match.center
                    self.state.mark_processed(center, fingerprint=fingerprint)
                    self._handle_one_moment(match, rect, window.handle)
                    self.controller.wait_random()
                    continue

                if self.state.like_count >= max_likes:
                    self.logger.info("已达到最大点赞数量限制：%s", max_likes)
                    break
                if self.controller.stop_requested():
                    self.logger.info("检测到停止热键，准备退出。")
                    break
                if self.state.scroll_count >= max_scroll_pages:
                    self.logger.info("已达到最大滚动页数限制：%s", max_scroll_pages)
                    break

                self.controller.scroll()
                self.state.mark_scroll()
                self.controller.wait_random()
        finally:
            self.logger.info("程序退出汇总：%s", self.state.summary())

    def capture_templates(self) -> None:
        self.logger.info("模板截图模式：请先打开 Windows 电脑版微信朋友圈页面。")
        window = self.window_manager.find_and_activate()
        rect = self.window_manager.get_rect(window.handle, fallback=window.wrapper)
        image, _ = self.screenshotter.capture_window(rect)
        output = self.project_root / "logs" / "window_capture.png"
        self.screenshotter.save_image(image, output)
        self.logger.info("已保存微信窗口截图：%s", output)
        self.logger.info("请从该截图中裁剪 more_button.png、like_button.png、cancel_like_button.png。")
        self.logger.info("裁剪后的模板请放入：%s", self.project_root / "assets" / "templates")

    def _handle_one_moment(self, more_match: Match, rect: WindowRect, window_handle: int) -> None:
        more_center = more_match.center
        more_screen = self._to_screen(more_center, rect)
        self.logger.info(
            "处理更多按钮：窗口坐标=%s，匹配分数=%.3f，scale=%.2f",
            more_center,
            more_match.score,
            more_match.scale,
        )
        self.controller.click(more_screen, label="更多按钮")
        self.controller.wait_after_click()

        rect_after_click = self.window_manager.get_rect(window_handle)
        _, menu_image = self.screenshotter.capture_window(rect_after_click)
        cancel_match = self._find_popup_action(
            menu_image,
            self._template_path("cancel_like_button"),
            float(self.vision_config.get("threshold_cancel_like", 0.82)),
            more_center,
        )
        like_match = self._find_popup_action(
            menu_image,
            self._template_path("like_button"),
            float(self.vision_config.get("threshold_like", 0.82)),
            more_center,
        )

        if cancel_match is not None:
            self.state.mark_skip()
            self.logger.info(
                "识别到取消点赞，说明已点过赞，跳过：窗口坐标=%s，分数=%.3f",
                cancel_match.center,
                cancel_match.score,
            )
            self._close_popup(rect_after_click)
            self.controller.wait_after_click()
            return

        if like_match is not None:
            like_screen = self._to_screen(like_match.center, rect_after_click)
            self.controller.click(like_screen, label="赞按钮")
            self.controller.wait_after_click()
            self.state.mark_like()
            self.logger.info(
                "点赞成功计数：%s，赞按钮窗口坐标=%s，分数=%.3f",
                self.state.like_count,
                like_match.center,
                like_match.score,
            )
            return

        self.state.mark_no_action()
        self.logger.warning("点击更多后未识别到赞或取消点赞，已跳过并关闭弹层。")
        self.screenshotter.save_debug_image(menu_image, prefix="menu_no_action")
        self._close_popup(rect_after_click)
        self.controller.wait_after_click()

    def _close_popup(self, rect: WindowRect) -> None:
        # 点一下窗口左上方空白区域关闭菜单，避免程序自己的 ESC 被识别成停止热键。
        close_point = (rect.left + 24, rect.top + 80)
        self.controller.click(close_point, label="关闭弹层空白处")

    def _find_more_buttons(self, image: Any) -> list[Match]:
        return self.vision.find_more_buttons(
            image=image,
            template_path=self._template_path("more_button"),
            threshold=float(self.vision_config.get("threshold_more", 0.82)),
            right_area_ratio=float(self.vision_config.get("right_area_ratio", 0.35)),
            scales=self.template_scales,
        )

    def _make_moment_fingerprint(self, image: np.ndarray, match: Match) -> str:
        height, width = image.shape[:2]
        center_x, center_y = match.center
        left = max(0, center_x - 460)
        right = min(width, center_x + 24)
        top = max(0, center_y - 170)
        bottom = min(height, center_y + 70)
        crop = image[top:bottom, left:right]
        if crop.size == 0:
            return ""

        gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY) if crop.ndim == 3 else crop
        resized = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA)
        mean_value = float(resized.mean())
        bits = resized > mean_value
        return "".join("1" if value else "0" for value in bits.flatten())

    def _find_popup_action(
        self,
        image: Any,
        template_path: Path,
        threshold: float,
        anchor: tuple[int, int],
    ) -> Match | None:
        return self.vision.find_popup_action(
            image=image,
            template_path=template_path,
            threshold=threshold,
            anchor=anchor,
            radius=int(self.vision_config.get("popup_search_radius", 260)),
            scales=self.template_scales,
        )

    def _template_path(self, key: str) -> Path:
        value = self.template_config.get(key)
        if not value:
            raise RuntimeError(f"配置缺少模板路径：templates.{key}")
        path = Path(value)
        if not path.is_absolute():
            path = self.project_root / path
        return path

    def _to_screen(self, point: tuple[int, int], rect: WindowRect) -> tuple[int, int]:
        x, y = point
        return rect.left + x, rect.top + y

    def _log_dry_run_matches(self, matches: list[Match], rect: WindowRect) -> None:
        if not matches:
            self.logger.warning("dry_run 未识别到更多按钮，请检查模板图片、DPI 缩放和微信窗口状态。")
            return

        for index, match in enumerate(matches, start=1):
            screen_point = self._to_screen(match.center, rect)
            self.logger.info(
                "[dry_run] 更多按钮 #%s：窗口坐标=%s，屏幕坐标=%s，分数=%.3f，scale=%.2f",
                index,
                match.center,
                screen_point,
                match.score,
                match.scale,
            )
