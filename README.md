# 微信朋友圈自动点赞工具

这是一个 Windows 电脑版微信朋友圈 UI 自动化示例项目。它只通过窗口激活、截图、OpenCV 模板匹配和鼠标键盘自动化工作，不做 Hook、注入、逆向协议、读取微信数据库或模拟微信接口请求。

默认配置启用 `dry_run: true`，第一次运行只识别当前可见区域并写日志，不会点击、不滚动。确认模板识别准确后，再手动把 `config.yaml` 中的 `app.dry_run` 改为 `false`。

## 环境要求

- Windows
- Python 3.9 或以上
- 已登录 Windows 电脑版微信
- 已手动打开微信朋友圈页面

## 安装

```bat
cd /d D:\Code\python\wechat_moments_auto_like
setup.bat
```

`setup.bat` 会创建 `.venv` 虚拟环境、升级 pip 并安装 `requirements.txt` 中的依赖。

## 进入虚拟环境

```bat
enter_venv.bat
```

## 运行

```bat
run.bat
```

也可以在虚拟环境中直接运行：

```bat
python main.py
```

强制 dry run：

```bat
python main.py --dry-run
```

查看参数：

```bat
python main.py --help
```

## 第一次校准模板

```bat
capture_templates.bat
```

模板截图模式会：

1. 查找并激活微信窗口。
2. 截取当前微信窗口。
3. 保存到 `logs/window_capture.png`。
4. 提示你从截图中裁剪模板。

需要准备并覆盖这些文件：

- `assets/templates/more_button.png`：右侧 `...` 更多按钮。
- `assets/templates/like_button.png`：弹层中的“赞”按钮。
- `assets/templates/cancel_like_button.png`：弹层中的“取消”或“取消点赞”按钮。

建议裁剪得尽量紧，只保留按钮主体。模板图片必须来自你当前电脑、当前微信版本和当前 DPI 缩放下的真实截图。

## 关闭 dry_run

确认日志中的识别坐标准确后，编辑 `config.yaml`：

```yaml
app:
  dry_run: false
```

保留 `max_likes`、`max_scroll_pages` 和随机延迟配置，不建议取消限制。

## 工作逻辑

程序会按以下流程运行：

1. 自动查找并激活微信窗口。
2. 截取微信朋友圈窗口区域。
3. 在当前可见区域右侧识别 `...` 更多按钮。
4. 从上到下依次点击 `...`。
5. 等待弹出黑色菜单。
6. 识别菜单里的“赞”或“取消点赞”。
7. 识别到“赞”则点击。
8. 识别到“取消”或“取消点赞”则跳过。
9. 每次操作加入随机延迟。
10. 当前屏幕处理完后向下滚动。
11. 同一屏通过坐标去重；滚动后只用最近 2 页的内容指纹识别重叠条目，避免长时间运行时把相似的新朋友圈误判为旧条目。
12. 达到最大点赞数量、最大滚动页数或按下 ESC 后退出。

## 安全说明

- 不包含账号密码逻辑。
- 不读取微信本地数据库。
- 不调用微信接口。
- 不注入微信进程。
- 不逆向微信协议。
- 不绕过微信安全机制。
- 请只在你自己的电脑和账号上谨慎使用。

## 常见问题

### 找不到微信窗口

确认 Windows 电脑版微信已启动、已登录，并且窗口没有最小化。程序默认优先按进程名匹配 `WeChat.exe`、`WeChatAppEx.exe`、`Weixin.exe`，再用窗口类名辅助判断，避免把资源管理器标题中的项目名 `wechat_moments_auto_like` 误识别成微信。

如果你的微信进程名不同，可以在 `config.yaml` 的 `window.process_names` 中添加实际进程名。不建议把 `allow_title_fallback` 改为 `true`，因为只按标题匹配容易误选资源管理器、编辑器或浏览器窗口。

### 模板识别不到

本项目自带的 PNG 是占位文件，必须用 `capture_templates.bat` 生成截图后手动裁剪真实模板。模板过大、包含太多背景或微信主题变化都会影响匹配。

请从 `logs/window_capture.png` 原图中按 100% 尺寸裁剪，不要从图片查看器的放大视图里重新截图。程序默认会尝试 `0.5`、`0.75`、`1.0`、`1.25` 多个模板缩放比例，但最稳定的方式仍然是使用原始尺寸模板。dry run 未识别到更多按钮时，会额外保存 `logs/dry_run_no_more_*.png` 便于检查当次实际截图。

### DPI 缩放导致识别不准

程序会尝试设置 DPI awareness，但不同机器仍可能存在缩放差异。建议在当前 DPI 设置下重新运行模板截图并裁剪模板。

### 微信窗口被遮挡

截图来自微信窗口所在屏幕区域。如果窗口被其他程序遮挡，识别结果会不准。运行前请让微信窗口保持可见。

### 运行一段时间后识别到了却不再点赞

新版只保留最近 `fingerprint_page_lookback` 个滚动页的短期指纹，指纹只负责过滤相邻页面的真实重叠，不会再拿新朋友圈和整个运行历史比较。日志会输出去重原因、命中页和指纹距离，便于判断是否为真实重叠。点击弹层后若没有确认识别到“赞”或“取消点赞”，默认最多重试 `action_retry_limit` 次，不会第一次失败就永久忽略。

### 未打开朋友圈页面

程序只做窗口级 UI 自动化，不会帮你导航到朋友圈。请先手动打开电脑版微信朋友圈页面。

## 运行检查

已在当前 Windows 环境执行检查：

- `setup.bat`：已成功创建 `.venv`，升级 pip，并安装 `requirements.txt` 中的依赖。
- `enter_venv.bat python main.py --help`：已成功输出命令行帮助。

当前模板 PNG 仍是占位文件，正式运行前必须先执行 `capture_templates.bat` 并用真实裁剪图覆盖模板。
