from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Windows 电脑版微信朋友圈 UI 自动化点赞工具",
    )
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="配置文件路径，默认使用项目目录下的 config.yaml",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="强制启用 dry_run，只输出识别结果，不点击、不滚动",
    )
    parser.add_argument(
        "--capture-templates",
        action="store_true",
        help="截取微信窗口截图，辅助裁剪模板图片",
    )
    return parser.parse_args()


def load_config(config_path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError("缺少 PyYAML 依赖，请先运行 setup.bat 安装依赖。") from exc

    if not config_path.exists():
        raise FileNotFoundError(f"找不到配置文件：{config_path}")

    with config_path.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file) or {}

    if not isinstance(config, dict):
        raise ValueError(f"配置文件格式不正确，应为 YAML 字典：{config_path}")

    return config


def main() -> int:
    args = parse_args()
    project_root = Path(__file__).resolve().parent
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = project_root / config_path

    try:
        config = load_config(config_path)
        if args.dry_run:
            config.setdefault("app", {})["dry_run"] = True

        from src.app import WeChatMomentsAutoLikeApp
        from src.logger import setup_logger

        logger = setup_logger(
            level=config.get("log", {}).get("level", "INFO"),
            log_file=project_root / config.get("log", {}).get("file", "logs/app.log"),
        )

        app = WeChatMomentsAutoLikeApp(
            config=config,
            project_root=project_root,
            logger=logger,
        )
        if args.capture_templates:
            app.capture_templates()
        else:
            app.run()
        return 0
    except KeyboardInterrupt:
        print("\n用户中断，程序已退出。")
        return 130
    except Exception as exc:
        print(f"运行失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
