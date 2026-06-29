from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

import mss
import numpy as np
from PIL import Image

from .window import WindowRect


class Screenshotter:
    def __init__(self, logger: logging.Logger, logs_dir: Path) -> None:
        self.logger = logger
        self.logs_dir = logs_dir
        self.logs_dir.mkdir(parents=True, exist_ok=True)

    def capture_window(self, rect: WindowRect) -> tuple[Image.Image, np.ndarray]:
        monitor = {
            "left": rect.left,
            "top": rect.top,
            "width": rect.width,
            "height": rect.height,
        }
        with mss.mss() as sct:
            shot = sct.grab(monitor)
            image = Image.frombytes("RGB", shot.size, shot.rgb)
        return image, np.array(image)

    def save_debug_image(self, image: Image.Image | np.ndarray, prefix: str = "debug") -> Path:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        output = self.logs_dir / f"{prefix}_{timestamp}.png"
        self.save_image(image, output)
        self.logger.info("已保存调试截图：%s", output)
        return output

    def save_image(self, image: Image.Image | np.ndarray, output: Path) -> Path:
        output.parent.mkdir(parents=True, exist_ok=True)
        pil_image = self._to_pil(image)
        pil_image.save(output)
        return output

    @staticmethod
    def _to_pil(image: Image.Image | np.ndarray) -> Image.Image:
        if isinstance(image, Image.Image):
            return image
        return Image.fromarray(image.astype("uint8"))
