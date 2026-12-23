# prism-themes

PrismOS 独立主题资源工程：一个 APP 功能核心，多个视觉与交互表现层。

## 当前阶段

P1.3.3.0d：仓库初始化，不包含可安装主题、外部代码加载实现、正式 Theme ABI 或发布产物。执行方式和二进制格式由 PrismOS 后续 P1.3.3 / P1.4.1 的验证确定。现有内置 FLUX 仍在 PrismOS，保留为救援桌面；不迁移或替换它。

## 职责

- **L1 必选基础皮肤**：配色、字体角色、背景、按钮、图标、列表、卡片、滑块、开关、导航、对话框等通用组件。
- **L2 可选覆盖**：按稳定 APP ID 提供专属图标、背景、插图和局部样式，不改变业务逻辑。
- **L3 可选独立 View**：通过版本化公开 APP View 契约实现不同布局、动画和交互，例如 `aster.hifi`；不复制播放、曲库、歌词、存储或频谱业务。
- 桌面主题、预览、主题提示音资源及其来源和许可记录。字体资源归 prism-fonts；用户独立字体/提示音选择优先于主题建议。

## 开发流程

1. PrismOS 定义并验证 Shell/Theme 宿主契约；prism-sdk 同步固定版本。
2. 本仓库依据公开契约制作主题及可选 View；prism-apps 保留 APP Core 和默认界面。
3. 使用 prism-sim 对 S31 460×460 进行主机预览、截图、输入回放和异常回退验证。
4. 在 FakePod Nano Pro 真机验证内存、刷新、音频连续性和恢复；主机结果不替代 S31 AOT 实机结果。
5. 资源校验、签名和发布由 prism-releases 负责，待发布阶段启用。

目录入口：[themes](themes/README.md)、[tools](tools/README.md)、[资源来源及许可](docs/RESOURCE_PROVENANCE.md)。

普通 APP 默认保留布局；L2 缺失回退 L1，L1 不可用回退系统默认组件，L3 不兼容回退 APP 默认 View，主题加载失败回退内置 FLUX。未适配的 APP 保持原界面。外部可执行内容未经可信来源、版本、权限和完整性验证不得加载。

参考：[PrismOS 开发计划](https://github.com/a505283042/PrismOS/blob/main/docs/DEVELOPMENT_PLAN.zh-CN.md)（第 5.1、13、14 章）。仓库当前仅为文档和目录脚手架；不存在可供设备安装的包，也不承诺现有 APP 已支持 Prism UI。

## P1.4.2d.9 工具开发分支
Prism Scene Studio v0.6 源码位于 [tools/scene-studio](tools/scene-studio/README.zh-CN.md)。支持 Photoshop 图层、H3 动画素材、路径精灵、9 个可配置时段及 03 上午/05 午后共享背景。需要 PrismOS 同阶段场景引擎；不含用户私有手绘素材、发布包或 S31 实机验收结论。
