from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np
from PIL import Image


@dataclass(frozen=True)
class Match:
    x: int
    y: int
    width: int
    height: int
    score: float
    scale: float = 1.0

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.width // 2, self.y + self.height // 2


class Vision:
    def __init__(self, logger: logging.Logger) -> None:
        self.logger = logger

    def find_template(
        self,
        image: Image.Image | np.ndarray,
        template_path: Path | str,
        threshold: float,
        scales: Iterable[float] | None = None,
    ) -> Match | None:
        matches = self.find_all_templates(image, template_path, threshold, scales=scales)
        if not matches:
            return None
        return max(matches, key=lambda item: item.score)

    def find_all_templates(
        self,
        image: Image.Image | np.ndarray,
        template_path: Path | str,
        threshold: float,
        scales: Iterable[float] | None = None,
    ) -> list[Match]:
        source = self._to_gray(image)
        template = self._load_template(Path(template_path))
        if template is None:
            return []

        source_height, source_width = source.shape[:2]

        raw_matches: list[Match] = []
        checked_sizes: set[tuple[int, int]] = set()
        for scale in self._normalize_scales(scales):
            scaled_template = self._resize_template(template, scale)
            template_height, template_width = scaled_template.shape[:2]
            if (template_width, template_height) in checked_sizes:
                continue
            checked_sizes.add((template_width, template_height))

            if template_width > source_width or template_height > source_height:
                self.logger.debug(
                    "模板尺寸大于搜索区域，跳过：%s，scale=%.2f，模板=%sx%s，区域=%sx%s",
                    template_path,
                    scale,
                    template_width,
                    template_height,
                    source_width,
                    source_height,
                )
                continue

            result = cv2.matchTemplate(source, scaled_template, cv2.TM_CCOEFF_NORMED)
            y_coords, x_coords = np.where(result >= threshold)
            raw_matches.extend(
                Match(
                    x=int(x),
                    y=int(y),
                    width=int(template_width),
                    height=int(template_height),
                    score=float(result[y, x]),
                    scale=float(scale),
                )
                for x, y in zip(x_coords, y_coords)
            )

        if not raw_matches:
            best_match = self._best_match_for_debug(source, template, scales)
            if best_match is not None:
                self.logger.debug(
                    "模板未达到阈值：%s，最佳分数=%.3f，scale=%.2f，位置=%s，阈值=%.2f",
                    template_path,
                    best_match.score,
                    best_match.scale,
                    best_match.center,
                    threshold,
                )
            return []

        return self.deduplicate_points(raw_matches, distance=20)

    def find_more_buttons(
        self,
        image: Image.Image | np.ndarray,
        template_path: Path | str,
        threshold: float,
        right_area_ratio: float,
        scales: Iterable[float] | None = None,
    ) -> list[Match]:
        source = self._to_numpy(image)
        height, width = source.shape[:2]
        start_x = int(width * (1 - max(0.05, min(right_area_ratio, 1.0))))
        roi = source[:, start_x:width]
        matches = self.find_all_templates(roi, template_path, threshold, scales=scales)
        adjusted = [
            Match(
                x=match.x + start_x,
                y=match.y,
                width=match.width,
                height=match.height,
                score=match.score,
                scale=match.scale,
            )
            for match in matches
        ]
        return sorted(adjusted, key=lambda item: (item.y, item.x))

    def find_popup_action(
        self,
        image: Image.Image | np.ndarray,
        template_path: Path | str,
        threshold: float,
        anchor: tuple[int, int],
        radius: int,
        scales: Iterable[float] | None = None,
    ) -> Match | None:
        source = self._to_numpy(image)
        height, width = source.shape[:2]
        anchor_x, anchor_y = anchor
        left = max(0, anchor_x - radius)
        top = max(0, anchor_y - radius)
        right = min(width, anchor_x + radius)
        bottom = min(height, anchor_y + radius)

        if left >= right or top >= bottom:
            self.logger.warning("弹层搜索区域无效，anchor=%s radius=%s", anchor, radius)
            return None

        roi = source[top:bottom, left:right]
        match = self.find_template(roi, template_path, threshold, scales=scales)
        if match is None:
            return None

        return Match(
            x=match.x + left,
            y=match.y + top,
            width=match.width,
            height=match.height,
            score=match.score,
            scale=match.scale,
        )

    def deduplicate_points(
        self,
        points: Iterable[Match | tuple[int, int]],
        distance: int = 20,
    ) -> list[Match]:
        matches: list[Match] = []
        for point in points:
            if isinstance(point, Match):
                match = point
            else:
                x, y = point
                match = Match(x=int(x), y=int(y), width=0, height=0, score=1.0)

            center_x, center_y = match.center
            duplicate_index: int | None = None
            for index, existing in enumerate(matches):
                existing_x, existing_y = existing.center
                if abs(center_x - existing_x) <= distance and abs(center_y - existing_y) <= distance:
                    duplicate_index = index
                    break

            if duplicate_index is None:
                matches.append(match)
            elif match.score > matches[duplicate_index].score:
                matches[duplicate_index] = match

        return sorted(matches, key=lambda item: (item.y, item.x))

    def _load_template(self, template_path: Path) -> np.ndarray | None:
        if not template_path.exists():
            self.logger.warning("模板文件不存在：%s。请先运行 capture_templates.bat 并裁剪模板。", template_path)
            return None

        template = cv2.imread(str(template_path), cv2.IMREAD_UNCHANGED)
        if template is None:
            self.logger.warning(
                "模板文件无法读取：%s。当前文件可能是占位文件，请用真实截图模板替换。",
                template_path,
            )
            return None

        if template.ndim == 3 and template.shape[2] == 4:
            template = cv2.cvtColor(template, cv2.COLOR_BGRA2GRAY)
        elif template.ndim == 3:
            template = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)

        height, width = template.shape[:2]
        if width < 4 or height < 4:
            self.logger.warning("模板尺寸过小，可能是占位模板，请重新裁剪：%s", template_path)
            return None

        return template

    def _best_match_for_debug(
        self,
        source: np.ndarray,
        template: np.ndarray,
        scales: Iterable[float] | None,
    ) -> Match | None:
        best: Match | None = None
        source_height, source_width = source.shape[:2]
        checked_sizes: set[tuple[int, int]] = set()
        for scale in self._normalize_scales(scales):
            scaled_template = self._resize_template(template, scale)
            template_height, template_width = scaled_template.shape[:2]
            if (template_width, template_height) in checked_sizes:
                continue
            checked_sizes.add((template_width, template_height))
            if template_width > source_width or template_height > source_height:
                continue
            result = cv2.matchTemplate(source, scaled_template, cv2.TM_CCOEFF_NORMED)
            _, max_val, _, max_loc = cv2.minMaxLoc(result)
            candidate = Match(
                x=int(max_loc[0]),
                y=int(max_loc[1]),
                width=int(template_width),
                height=int(template_height),
                score=float(max_val),
                scale=float(scale),
            )
            if best is None or candidate.score > best.score:
                best = candidate
        return best

    @staticmethod
    def _normalize_scales(scales: Iterable[float] | None) -> list[float]:
        values = [float(scale) for scale in (scales or [1.0]) if float(scale) > 0]
        if 1.0 not in values:
            values.append(1.0)
        return sorted(set(values))

    @staticmethod
    def _resize_template(template: np.ndarray, scale: float) -> np.ndarray:
        if abs(scale - 1.0) < 0.001:
            return template
        interpolation = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
        resized = cv2.resize(template, None, fx=scale, fy=scale, interpolation=interpolation)
        if resized.shape[0] < 4 or resized.shape[1] < 4:
            return template
        return resized

    @staticmethod
    def _to_numpy(image: Image.Image | np.ndarray) -> np.ndarray:
        if isinstance(image, Image.Image):
            return np.array(image)
        return image

    def _to_gray(self, image: Image.Image | np.ndarray) -> np.ndarray:
        source = self._to_numpy(image)
        if source.ndim == 2:
            return source
        if source.shape[2] == 4:
            return cv2.cvtColor(source, cv2.COLOR_RGBA2GRAY)
        return cv2.cvtColor(source, cv2.COLOR_RGB2GRAY)


def find_template(
    image: Image.Image | np.ndarray,
    template_path: Path | str,
    threshold: float,
    scales: Iterable[float] | None = None,
) -> Match | None:
    """模块级便捷函数，便于单独调试模板匹配。"""
    return Vision(logging.getLogger("wechat_moments_auto_like")).find_template(
        image=image,
        template_path=template_path,
        threshold=threshold,
        scales=scales,
    )


def find_all_templates(
    image: Image.Image | np.ndarray,
    template_path: Path | str,
    threshold: float,
    scales: Iterable[float] | None = None,
) -> list[Match]:
    """模块级便捷函数，返回所有去重后的匹配点。"""
    return Vision(logging.getLogger("wechat_moments_auto_like")).find_all_templates(
        image=image,
        template_path=template_path,
        threshold=threshold,
        scales=scales,
    )


def deduplicate_points(
    points: Iterable[Match | tuple[int, int]],
    distance: int = 20,
) -> list[Match]:
    """模块级便捷函数，用于去重模板匹配结果。"""
    return Vision(logging.getLogger("wechat_moments_auto_like")).deduplicate_points(
        points=points,
        distance=distance,
    )
