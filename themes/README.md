# 主题源码目录

每套主题使用稳定、唯一的 theme ID；以下是开发计划中的建议组织方式，并非已冻结的设备安装格式或 JSON schema。

```text
themes/<theme-id>/
  theme.json               # 待契约明确后制定的清单
  desktop/                 # 桌面布局及资源
  ui/
    palette.json           # 语义色彩候选
    metrics.json           # 尺寸、间距候选
    backgrounds/
    buttons/
    icons/
    cards/
    lists/
    sliders/
    toggles/
    navigation/
    dialogs/
    progress/
  app-overrides/<app-id>/   # 可选 L2
  views/<app-id>/           # 可选 L3
  sounds/
  preview/
```

组件资源以稳定语义 ID（例如 `icon.play`）引用，不把主题私有路径写入 APP。具体清单字段、API/ABI、设备能力要求、包格式和安装路径须在宿主契约确定后再实现。此目录尚无实际主题；不创建虚假的可安装示例。

首批预览目标：FakePod Nano Pro / ESP32-S31 / CO5300 / 460×460。预览应记录主题、宿主、SDK、模拟器及 APP 的提交，以及分辨率、交互用例和回退结果。实机验收另记录。
