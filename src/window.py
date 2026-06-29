from __future__ import annotations

import ctypes
import logging
import time
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class WindowRect:
    left: int
    top: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height


@dataclass
class WindowInfo:
    title: str
    handle: int
    rect: WindowRect
    wrapper: Any
    process_name: str = ""
    class_name: str = ""


class WeChatWindowManager:
    def __init__(self, config: dict[str, Any], logger: logging.Logger) -> None:
        self.config = config
        self.logger = logger
        self.required_title_keywords = config.get("required_title_keywords") or []
        self.title_keywords = config.get("title_keywords") or ["微信", "WeChat"]
        self.preferred_title_keywords = config.get("preferred_title_keywords") or ["朋友圈"]
        self.process_names = config.get("process_names") or [
            "WeChat.exe",
            "WeChatAppEx.exe",
            "Weixin.exe",
        ]
        self.class_keywords = config.get("class_keywords") or ["WeChat", "Weixin"]
        self.allow_title_fallback = bool(config.get("allow_title_fallback", False))
        self.activate_timeout = float(config.get("activate_timeout", 5))
        self._set_dpi_aware()

    def find_and_activate(self) -> WindowInfo:
        end_time = time.time() + self.activate_timeout
        last_error: Exception | None = None

        while time.time() <= end_time:
            try:
                window = self._find_window()
                self._activate_window(window.wrapper)
                refreshed_rect = self.get_rect(window.handle, fallback=window.wrapper)
                window.rect = refreshed_rect
                self.logger.info(
                    "已激活微信窗口：%s，进程=%s，类名=%s，区域=(%s,%s,%s,%s)",
                    window.title,
                    window.process_name or "unknown",
                    window.class_name or "unknown",
                    refreshed_rect.left,
                    refreshed_rect.top,
                    refreshed_rect.width,
                    refreshed_rect.height,
                )
                return window
            except Exception as exc:
                last_error = exc
                time.sleep(0.4)

        keywords = " / ".join(self.title_keywords)
        required_keywords = " / ".join(self.required_title_keywords) or "未限制"
        processes = " / ".join(self.process_names)
        raise RuntimeError(
            f"找不到可用的微信窗口。请确认 Windows 电脑版微信已登录，朋友圈页面已打开。"
            f"默认会匹配这些微信进程：{processes}；标题关键词仅作辅助：{keywords}。"
            f"当前要求窗口标题包含：{required_keywords}。"
            f"最后错误：{last_error}"
        )

    def get_rect(self, window: Any, fallback: Any | None = None) -> WindowRect:
        handle = self._extract_handle(window)
        if handle:
            rect = self._get_rect_by_handle(handle)
            if rect is not None:
                return rect
            if fallback is None:
                raise RuntimeError("微信窗口句柄已失效或不可见。")

        wrapper = fallback if fallback is not None else window
        try:
            rect = wrapper.rectangle()
            return self._make_rect(
                left=int(rect.left),
                top=int(rect.top),
                right=int(rect.right),
                bottom=int(rect.bottom),
            )
        except Exception as exc:
            raise RuntimeError(f"微信窗口区域获取失败，可能被最小化或不可见：{exc}") from exc

    def _find_window(self) -> WindowInfo:
        from pywinauto import Desktop

        windows: list[Any] = []
        for backend in ("uia", "win32"):
            try:
                desktop = Desktop(backend=backend)
                windows = desktop.windows()
                if windows:
                    break
            except Exception as exc:
                self.logger.debug("使用 %s 后端枚举窗口失败：%s", backend, exc)

        candidates: list[WindowInfo] = []
        for wrapper in windows:
            try:
                title = (wrapper.window_text() or "").strip()
                handle = int(wrapper.handle)
                process_name = self._get_window_process_name(handle)
                class_name = self._get_window_class_name(wrapper)
                if not self._matches_wechat_window(title, process_name, class_name):
                    continue
                if hasattr(wrapper, "is_visible") and not wrapper.is_visible():
                    continue
                rect = self.get_rect(handle, fallback=wrapper)
                candidates.append(
                    WindowInfo(
                        title=title or "(无标题)",
                        handle=handle,
                        rect=rect,
                        wrapper=wrapper,
                        process_name=process_name,
                        class_name=class_name,
                    )
                )
            except Exception as exc:
                self.logger.debug("跳过不可用窗口：%s", exc)

        if not candidates:
            raise RuntimeError("未枚举到进程名或类名匹配的微信窗口。")

        # 优先选择“朋友圈”窗口；面积只作为同优先级下的兜底排序。
        candidates.sort(key=self._candidate_sort_key, reverse=True)
        return candidates[0]

    def _candidate_sort_key(self, candidate: WindowInfo) -> tuple[int, int, int]:
        title = candidate.title or ""
        preferred = int(
            any(keyword.lower() in title.lower() for keyword in self.preferred_title_keywords if keyword)
        )
        title_match = int(
            any(keyword.lower() in title.lower() for keyword in self.title_keywords if keyword)
        )
        area = candidate.rect.width * candidate.rect.height
        return preferred, title_match, area

    def _matches_wechat_window(self, title: str, process_name: str, class_name: str) -> bool:
        if self.required_title_keywords and not any(
            keyword.lower() in title.lower()
            for keyword in self.required_title_keywords
            if keyword
        ):
            return False

        process_match = any(
            process_name.lower() == expected.lower()
            for expected in self.process_names
            if expected
        )
        if process_match:
            return True

        class_match = any(
            keyword.lower() in class_name.lower()
            for keyword in self.class_keywords
            if keyword
        )
        if class_match:
            return True

        title_match = bool(title) and any(
            keyword.lower() in title.lower()
            for keyword in self.title_keywords
            if keyword
        )
        if title_match and self.allow_title_fallback:
            self.logger.warning(
                "使用标题兜底匹配窗口：title=%s。若误匹配，请保持 allow_title_fallback=false。",
                title,
            )
            return True

        if title_match:
            self.logger.debug(
                "标题像微信但进程/类名不匹配，已跳过：title=%s process=%s class=%s",
                title,
                process_name or "unknown",
                class_name or "unknown",
            )
        return False

    def _get_window_class_name(self, wrapper: Any) -> str:
        try:
            return str(wrapper.class_name() or "")
        except Exception:
            return ""

    def _extract_handle(self, window: Any) -> int | None:
        try:
            if isinstance(window, int):
                return int(window)
            handle = getattr(window, "handle", None)
            if handle:
                return int(handle)
        except Exception:
            return None
        return None

    def _get_rect_by_handle(self, handle: int) -> WindowRect | None:
        try:
            user32 = ctypes.windll.user32
            user32.IsWindow.argtypes = [wintypes.HWND]
            user32.IsWindow.restype = wintypes.BOOL
            user32.IsIconic.argtypes = [wintypes.HWND]
            user32.IsIconic.restype = wintypes.BOOL
            user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
            user32.GetWindowRect.restype = wintypes.BOOL

            if not user32.IsWindow(handle):
                return None
            if user32.IsIconic(handle):
                raise RuntimeError("微信窗口已最小化。")

            rect = wintypes.RECT()
            if not user32.GetWindowRect(handle, ctypes.byref(rect)):
                return None
            return self._make_rect(
                left=int(rect.left),
                top=int(rect.top),
                right=int(rect.right),
                bottom=int(rect.bottom),
            )
        except RuntimeError:
            raise
        except Exception as exc:
            self.logger.debug("Win32 获取窗口区域失败：handle=%s error=%s", handle, exc)
            return None

    @staticmethod
    def _make_rect(left: int, top: int, right: int, bottom: int) -> WindowRect:
        width = max(0, right - left)
        height = max(0, bottom - top)
        if width <= 0 or height <= 0:
            raise RuntimeError("微信窗口区域无效，可能被最小化或不可见。")
        return WindowRect(left=left, top=top, width=width, height=height)

    def _get_window_process_name(self, handle: int) -> str:
        pid = ctypes.c_ulong()
        try:
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(ctypes.c_ulong)]
            user32.GetWindowThreadProcessId.restype = ctypes.c_ulong
            kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.QueryFullProcessImageNameW.argtypes = [
                wintypes.HANDLE,
                wintypes.DWORD,
                wintypes.LPWSTR,
                ctypes.POINTER(wintypes.DWORD),
            ]
            kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.CloseHandle.restype = wintypes.BOOL

            user32.GetWindowThreadProcessId(int(handle), ctypes.byref(pid))
            if not pid.value:
                return ""

            process = kernel32.OpenProcess(
                0x1000,  # PROCESS_QUERY_LIMITED_INFORMATION
                False,
                pid.value,
            )
            if not process:
                return ""

            try:
                buffer = ctypes.create_unicode_buffer(4096)
                size = wintypes.DWORD(len(buffer))
                ok = kernel32.QueryFullProcessImageNameW(
                    process,
                    0,
                    buffer,
                    ctypes.byref(size),
                )
                if not ok:
                    return ""
                return Path(buffer.value).name
            finally:
                kernel32.CloseHandle(process)
        except Exception as exc:
            self.logger.debug("读取窗口进程名失败：handle=%s error=%s", handle, exc)
            return ""

    def _activate_window(self, wrapper: Any) -> None:
        try:
            if hasattr(wrapper, "restore"):
                wrapper.restore()
        except Exception:
            pass

        try:
            wrapper.set_focus()
        except Exception as exc:
            raise RuntimeError(f"激活微信窗口失败，请手动点一下微信窗口后重试：{exc}") from exc

    def _set_dpi_aware(self) -> None:
        # 避免 Windows DPI 缩放导致截图坐标和点击坐标不一致。
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                self.logger.debug("设置 DPI awareness 失败，继续运行。")
