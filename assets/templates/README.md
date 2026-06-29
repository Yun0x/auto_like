# 模板图片说明

这里的三个 PNG 文件目前只是占位文件，不是真实模板。

第一次使用前请运行：

```bat
capture_templates.bat
```

程序会把当前微信窗口保存到 `logs/window_capture.png`。请使用截图或图片编辑工具从这张图中裁剪：

- `more_button.png`：朋友圈右侧的 `...` 更多按钮。
- `like_button.png`：点击 `...` 后黑色菜单里的“赞”按钮。
- `cancel_like_button.png`：黑色菜单里的“取消”或“取消点赞”按钮。

裁剪后用真实 PNG 覆盖本目录下的同名文件。建议裁剪范围只包含目标按钮本身，周围背景不要留太多。
