# Prism Scene Studio v0.7
Photoshop + AI 视频 → Prism2D / PrismOS schema 2（FakePod S31 460×460）

## v0.7：P1.4.2d.10 短命名、批量编辑、四张天气底图

**推荐直接用短 Photoshop 图层名。** v0.7 自动识别如下约定；不需要在 PS 名称中填写长串参数：

| 素材 | 推荐图层名 |
|---|---|
| 01 晨曦 / 02 日出 | sky.dawn / sky.sunrise |
| 03 上午与 05 午后共用 | sky.morning |
| 04 正午 | sky.noon |
| 06 傍晚 / 07 黄昏 | sky.evening / sky.dusk |
| 08 暮光 / 09 深夜 | sky.twilight / sky.night |
| 雨天 / 雨夜 | sky.rain.day / sky.rain.night |
| 雪天 / 雪夜 | sky.snow.day / sky.snow.night |
| 前景草 1 / 2 / 3 | grass_1.day / grass_2.day / grass_3.day |
| 夜晚对应草 | grass_1.night / grass_2.night / grass_3.night |
| 右树、左灌木 | bigtree.right.day / tree.left.day |
| 夜晚的树、灌木 | bigtree.right.night / tree.left.night |
| 女孩 | character.girl.day / character.girl.night |
| 猫咪 | character.cat.day / character.cat.night |
| 音符 | decoration.music |

- 背景是全画布不透明 PNG；共 12 张（8 张时间底图 + 4 张天气底图）。03/05 共用一张，无需重复复制。全部天空层置于其他精灵之下，PS 原有前后层级由导出清单保留。
- .day = 晨曦至黄昏 7 个时段，启用时间轴轻微着色；.night = 暮光与深夜 2 个时段，不再着色。这两个快捷掩码按标准九时段的名称定义；自定义时间轴可手动调整掩码。每个角色的昼夜图层必须在 PS 中相邻，女孩槽 1 / 猫咪槽 2，默认变体 1；已有 @slot/@variant/@p/@w/@lit/@role/@when 可覆盖识别值。无需落地阴影；删除原图层或将用途设为 skip。
- Ctrl / Shift 多选；列表中的「全天 / 白天 / 夜晚」直接只改选中 sprite 的时段，不动着色、动作或天气。「批量设置…」按需统一时段、着色、触发、天气，默认全部保持原值；拒绝混选背景/UI。逐层详细设置仍用「应用单层设置」。
- 新导入自动识别；同名旧 scene-settings.json 的手工设置仍优先。若需重新识别旧设置，可选中 sprite 后点「按名称识别」并确认，重置角色/时段/天气/触发/着色/槽位到命名规则，但保留动作帧、路径和几何。PSD 和 PNG 不会被修改。
- 原始长图层名或中文名称只在 Windows 工具及 settings/layers.json 中使用；正式 manifest 的精灵路径仍为 layers/ly-NNN.rgb565a8，坐标、角色、天气等为结构化数据，不会把 Photoshop 长名称传给 ESP32。
- 雨/雪夜底图由时间轴的夜间标记决定（默认 08/09）。天气底图允许缺省：夜间先选同天气夜图，再选普通雨/雪图，最后回到当前时段背景；白天选普通天气图或当前时段背景。晴、多云、阴、雾仍走时间轴。天气粒子和人物、草木条件不受底图替换影响。预览选择天气即可检查，无须改电脑时钟；天气图可能自带远景光照，前景仍按原条件渲染。
- 四张天气底图只为 SD 多占 1,692,800 字节（约 1.61 MiB），运行时仍只保留一张 423,200 B RGB565 底图；不提高缓存限额。导出 weather_sky 字段时必须使用 d.10 或更新兼容引擎。仅打包时间轴/前景、不使用天气底图时仍兼容 d.9。
- 35 项 Python 测试通过，1 项真实 Tk GUI 测试因无显示器跳过；JSX mock 通过。新增打包与 C 选择器交叉验证全天 1440 分钟，校验角色昼夜、四天气底图、缓存不增长、缺图回退及错误素材。Windows GUI、native LVGL 画面和 S31 真机仍需验收。

## v0.5：P1.4.2d.8 可视化路径动画

**路径主题必须使用 d.7 或更新且兼容的 Prism2D 引擎；不需要为本工具另外编译引擎。** 无路径的旧主题、v0.4 设置、PS 导入和 H3 视频/透明动画仍可使用。建议解压到独立新目录，不覆盖 v0.4。

### 操作步骤

1. 双击 `start-studio.cmd`，打开 PS 的 `layers.json`，载入已有 `scene-settings.json`。
2. 选鸟、蝴蝶、叶片等独立 sprite（可为透明静态 PNG 或已导入的 clip.json）。原尺寸必须 ≤128×128；若是 H3 动作，建议转换时先将目标框缩到合适大小，保留统一联合 Alpha 边界。无需为每条飞行路径重生成动作。
3. 点击图层下方 **路径动画…**。窗口左侧为 460×460 场景及画布外编辑区，右侧为关键帧表。选择「飞行模板」即可生成从左飞入、中央拉近、右侧飞出的三点路径；默认路径从原 PS 位置起步并回到原位置。
4. 点击编号或表格行选点，在预览画面直接拖动编号；也可精确修改时间(ms)、X/Y（屏幕锚点）、缩放(%)、透明度(0–255)，点击「应用关键帧及锚点」。统一锚点可设中心、底部居中或自定义 X/Y 百分比。改变锚点会改变精灵相对路径的位置。
5. 拖动时间轴到两点之间，点「插入关键帧」；若当前位置已有点，自动尝试在所选点和相邻点的中间插入。只允许删除中间点，起点为 0、终点为循环时长。最多 8 点。可以用「适合全部路径」显示屏外关键帧，或「仅看屏幕」。XY 数值允许 -460..920。
6. 「播放/暂停」循环预览，独立播放原始拍翅等动作帧；拖动时间轴可检查指定时间，最后一帧只在编辑器中可停留检查；真正引擎在最后时刻回到 0。实际路径为分段线性，首尾相同或都离屏才能无跳变。黄色框为当前精灵矩形，蓝色编号点为锚点；红色十字显示当前锚点。
7. 点「保存路径到图层」应用本次编辑，同时自动选择 2d renderer；取消不会改动原项目。主窗口「保存设置」将路径和锚点写入 scene-settings.json；「生成主题包」将其导出到 schema 2 manifest。复制到虚拟 SD 卡后通过 d.7 模拟器测试。PSD、PNG、原动作帧文件保持不变，不为不同缩放保存额外副本。

编辑器为方便定位会强制显示所选层（即使当前天气/时段不激活）；主窗口和真实运行时仍遵循条件与角色槽筛选。预览采用 RGBA 合成，整数关键帧/最近邻采样与 d.7 一致，但 RGB565 量化、真实 UI、天气粒子、演员过渡等以运行时为准。

### 路径诊断示例（没有 PS 素材也可试）

PowerShell:
```powershell
py -3.13 make_path_demo.py --out .\path-demo-project
.\start-studio.cmd
```
打开 `path-demo-project\layers.json`（自动载入同目录设置），选 `effect.bird` 后进入路径动画。示例为本工具生成的原创几何图形诊断素材，不是最终手绘素材。生成目录必须不存在。CLI 打包：
```powershell
py -3.13 studio.py --project .\path-demo-project\layers.json --settings .\path-demo-project\scene-settings.json --out .\prism.path-demo --renderer 2d
```
将 `prism.path-demo` 复制到虚拟 SD 的 `aster/themes/` 下，在 d.7 模拟器使用 `--scene-theme prism.path-demo --scene-renderer 2d --scene-cache-mib 2`。

### 兼容与验收

- 使用 d.7 的原生 `anchor:[ax,ay]`、`track:[[ms,x,y,scale_permille,opacity],...]`，2–8 点、10–200% 缩放、源与目标边长 ≤128，时间 200–600000 ms，透明度 0–255；无旋转字段或控件。曲线/缓动及粒子发射器在后续阶段。
- 30 项 Python 回归通过（含 d.7 C 解析和 1200 组 C/Python 轨迹 pose 对比），JSX mock 通过；诊断项目 CLI 生成/打包成功。原生 d.7 引擎和 SDK 无改动。
- 本次环境没有可用 GUI display，Tk 真实交互未在本机运行。Windows 验证可直接执行 `py -3.13 test_path_gui.py`（会创建真实 Tk 窗口并模拟关键帧拖动、时间轴、插入、保存和取消），然后手工预览确认。S31 真机未验证。

## v0.4：PS → H3 参考素材 → 动画回填

兼容 d.5 schema 2 引擎，原有视频、PS 导出、v0.3 clip.json 及设置可以继续使用，不用重编固件。建议解压到新的目录，不覆盖旧工具。

### 1. 生成参考图

在 Scene Studio 中打开原 PS layers.json（可载入旧设置），选中原始角色/动物/草木 sprite，点击 **H3 参考图**。工具直接读取原始全画布透明 PNG（920×920 等真实源分辨率），按 Alpha 裁剪、等比缩放、居中留白，并合成纯绿背景。默认 768×768，每侧至少留白 12%，可选横/竖版尺寸与背景色；尾巴、树枝动作较大时增大留白。绿色植物宜选择品红 #ff00ff，工具会提示与色键相近的前景像素。普通不透明 PNG 没有语义抠像能力，必须先在 PS 中抠成透明图层。

输出新文件夹（不会修改 PS）：
    h3-reference/
      reference.png       RGB 纯色底，交给 H3
      subject.png         原尺寸透明裁剪素材
      reference.json      原图层名、源联合边界、460 目标框和底部中心锚点、色键、参考图尺寸
      prompt.zh-CN.txt    生成参考提示词

也可双击 start-reference.cmd，单独选择透明 PNG；独立模式不推断其场景坐标。
CLI（独立 PNG 可显式指定原场景框）：
    py -3.13 reference.py --png D:\ESP32\art\girl.png --box 40 210 155 195 --key "#00ff00" --out D:\ESP32\art\girl-h3-ref

### 2. H3 动画回填

把 reference.png 交给 H3，保持固定镜头、位置、形象和纯色背景。原始参考不是强制要求：其他来源的透明视频、纯色背景视频、不同尺寸的角色同样可以转换。H3 若改变人物姿势、比例、角色画风或遮挡，仍需要人工确认，不提供 AI 骨骼/语义对齐。

选中原图层 → AI 视频转动画 → 可点击「读取 H3 参考清单」继承参考图色键、460 目标框 → 选择生成的视频 → 8 FPS / 24 帧，转换。默认绿幕 #00ff00，其他背景色需匹配。全部帧不透明时会明确警告，导出需再次确认。Alpha WebM/Matroska VP8/VP9 在 ffprobe 可用且声明 alpha_mode=1 时选择 libvpx 解码，若抽取完全不透明会拒绝；需安装带 libvpx 的 FFmpeg，不能保证所有视频容器和编码器。

导入 clip.json 时选择「替换选中的图层」→「自动适配 PS 原图层大小与落地位置」。无论动画原始位置是哪里，全部帧使用统一 Alpha 联合边界，等比缩放到原始目标框内，水平居中、底部对齐，保留原 Z、时段、天气、角色槽及变体。对于不同体型或撑伞等外轮廓变化大的动作，请人工调整转换器中的目标框，导入时选择保留动画自带坐标；不会拉伸或逐帧重定位。重载新保存的设置会重现适配；旧 v0.3 设置保持原来动画坐标，需主动重新导入一次来启用自动适配。

### 3. 验证

20 项 Python 测试通过（原有 15 项及新增 5 项）：参考图尺寸/留白/Alpha、色键冲突、自动回填和设置重载、完全不透明动画拒绝、VP9 WebM 透明通道。既有 d.5 C 场景契约与 JSX mock 测试继续通过。真实上传的 H3 女孩/猫咪 MP4 各抽24帧，绿幕处理及从全屏动画适配示例目标框验证通过。没有取得用户实际 Photoshop 导出的图层，因此例子中的目标框为参考；未在 Windows Tk/Photoshop 实际操作或在 S31 真机验证。

## v0.3：主题磁盘规模与驻留缓存分离

本版本与 P1.4.2d.5 同步，**必须使用 d.5 或更新的兼容引擎**。旧 d.4 对全部帧计入缓存且最多 16 帧，因此不能以本工具预算直接验收旧引擎。
- 主题目录/资源文件不限制为 512 KiB 或 3 MiB。不活动素材只做完整文件长度校验，不驻留。
- 1–2 帧驻留，3 帧以上流式需求读取双 bank。引擎允许至多 1024 帧；本工作站转换器/PNG 导入暂限 64 帧，防止一次转换占用过多主机内存，后续再支持更长序列的流式编辑。
- 报告显示完整磁盘体积与当前场景保守驻留预算，动画片段另显示 resident_frames、resident_packed_bytes、resident_expanded_bytes。expanded_bytes 仍表示全序列假设完全展开的体积，不是实际驻留量。
- 原始 PSD、视频及裁剪帧保持原来的目录格式，v0.2 的 clip.json 可导入，无需重新生成素材；不覆盖原资源。
- Native 已支持同步需求读；暂未实现异步提前预取或 S31 真机音频优先。

## 0. AI 前景动画工作流

在 MiniMax H3 或其他图生视频工具中，**每个角色单独生成**短动画：固定机位、固定画风、纯品红 #ff00ff（若物件本身含品红则选择其他纯色）、无阴影、无环境、无推拉镜头，角色四周留空。人物的轻微呼吸、眨眼、摆手，猫的尾巴和耳朵活动、树叶轻摆都合适。可以从 4 秒视频中选择首尾接近的 1.5 秒片段。不要将天空、城堡、草地和角色一起做成循环视频。

Windows 安装 Python 3.13（含 Tk）、FFmpeg 后，PowerShell 检查：
    py -3.13 --version
    ffmpeg -version
    py -3.13 -m pip install -r requirements.txt

FFmpeg 未加入 PATH 时，可以直接在转换器里选择其 ffmpeg.exe。工具不自带 FFmpeg，也不调用 H3 API、不上传视频。

1. 双击 start-studio.cmd，打开原 PS 图层清单，选中女孩或猫咪占位图层。
2. 点“AI 视频转动画”进入转换器；如果不需要完整主题，也可双击 start-animation.cmd 单独运行。
3. 选择 MP4/MOV/WebM 等本地视频。设置起点（秒）、采样 FPS（1–10）、帧数（2–64）。建议先 8 FPS、12 帧。
4. 选背景颜色并调节色键阈值和边缘柔化。已有透明通道的素材可关闭色键，原 alpha 保留（微弱 alpha 噪声默认清理）。
5. 检查目标框 x/y/w/h（均是 460 画布坐标），从所选 PS 图层进入时自动沿用其边界框。全部帧使用**同一个透明像素联合边界、相同缩放、相同锚点**，在框内等比适配、水平居中、底部对齐。不会把每帧重新居中。角色尺寸或地面锚点还需人工看预览调整；这不是 AI 稳定/骨骼绑定。
6. 循环播放、拖动帧索引、检查背景边缘与首尾差异。默认保留连续重复帧的动作停顿；可选择精确重复帧去重、移除与首帧完全相同的尾帧（会缩短时长）。不自动生成过渡帧或强制变成无缝循环。
7. 导出到新文件夹。回到场景工具，选择替换原选中图层（保留 Z 顺序和图层选项），或追加动画图层（位于最前景）。也可随时手工“导入动画”选择 clip.json。
8. 设置角色槽和变体。推荐在 PS 中提前建立连续占位图层（如 character.girl@slot=1@variant=1、character.boy@slot=1@variant=2、character.cat@slot=2@variant=1、character.dog@slot=2@variant=2），分别替换；同一槽必须连续，每种变体在每个时段/天气/播放状态都须有素材。
9. 选择 2d 渲染预算（默认 2 MiB），预览时段、天气、角色变体和帧动画，保存完整场景设置并“生成主题包”。

输出结构：
    character-idle/
      clip.json                 460 坐标、帧数、FPS、开销与诊断
      frames/frame-000.png     透明、尺寸统一的逐帧原稿
      sprite.rgb565a8           逐帧连续 RGB565 小端 + A8（二进制 3B/像素）
      layer-entry.json          schema 2 层片段（不是完整主题）

clip.json 引用的 PNG 帧需与文件夹一起保留，Scene Studio 从 PNG 重新打包，不依赖预生成 raw 文件。动画包本身不是可安装主题或独立角色安装包。
Linux/Windows CLI：
    py -3.13 animation.py --video D:\ESP32\art\girl-idle.mp4 --start 0 --fps 8 --frames 12 --box 20 230 130 160 --key "#ff00ff" --out D:\ESP32\art\girl-idle
    py -3.13 studio.py --project D:\ESP32\YourExport\layers.json --animation "character.girl=D:\ESP32\art\girl-idle\clip.json" --renderer 2d --out D:\ESP32\Themes\prism.storybook

预算：每张裁剪后的动画帧磁盘成本宽×高×3，参考解码缓存宽×高×4，磁盘总长随总帧数线性增加，驻留仅计 min(frames,2)。例如 130×160×8 帧为 487.5 KiB 二进制，双帧展开驻留 162.5 KiB；2D 预算另保守计入背景和 RGB565 合成画布各 423200B，以及 16384B 保留。预算以 70 种状态中最重者为准；互斥角色变体不同时驻留。动画转换器只显示该片段的保守最低场景预算，整个场景由 Scene Studio 统一检查。

色键仅适用于纯色可分离背景，不是语义抠像；视频压缩、背景不纯、角色边缘变化可能带来色边或闪烁。应先人工确认每帧。暂不支持独立动作状态机、自动语义抠像、自动生成入场/退场帧或直接在 ESP32 播 MP4。

## 1. Photoshop 作图

推荐新建 **920×920、RGB 8位、sRGB IEC61966-2.1** 文档（2 倍细节）。460×460 或 1840×1840 也可以。所有层保持同一张画布，PSD 保留原稿。不要分别裁切后再交给工具。

根图层从上到下示例：

    ui.clock               （可选，纯色定位矩形，仅用于系统控件）
    grass
    cat
    girl
    tree@p=night           （隐藏的夜景版，可继续导出）
    tree@p=dawn+morning+afternoon+dusk
    castle
    cloud
    sky.night
    sky.dusk
    sky.afternoon
    sky.morning
    sky.dawn

五张天空必须在所有实际精灵的下面，且每张天空完整覆盖画布、完全不透明。画面物件使用透明背景。
每个根层或根图层组是一项独立运行时素材。组内的蒙版、效果等由 Photoshop 合成到该素材，组内子层**不会独立移动**。想让树叶、猫尾、云、瀑布独立动，必须把它们拆成不同的根层/根图层组。
根图层组尽量使用 Normal/正常混合；穿透、叠加、正片叠底、跨根剪贴蒙版、跨图层调整层无法等价复现。把这些效果限制在各自的组内或先在副本中烘焙。
所有根层名字必须唯一，隐藏根层也会导出（用时段/天气条件控制显示）。不想导出的根层命名为 skip.xxx。
不要把时间、状态栏、APP、设置等文字画进天空或景物。

约定：
- 五张不透明背景（可包含合成城堡）：sky.dawn / sky.morning / sky.afternoon / sky.dusk / sky.night。
- 其他名称可使用中文，默认独立常驻 sprite；可在 GUI 中修改其用途。
- 可在名称上增加标签，例如 tree@p=night 或 cloud@p=dawn+morning@w=clear+cloudy。
- @role=tree / @role=character 等可指定语义；@when=playing 仅播放时出现。
- 可选 UI 定位层：ui.brand ui.clock ui.date ui.status ui.apps ui.settings ui.rescue ui.catalog。用纯色填充矩形（不要圆角、阴影、半透明羽化），工具从透明边界取矩形坐标。这类层不输出到主题图层。没有时使用当前 Storybook 默认 UI 位置。
- 如果同一素材需多个时段变化，可分别建立独立根层，用时段标签分配；不要用整幅壁纸代替所有景物。

## 2. 自动导出（Photoshop）

先保存 PSD 原稿。Photoshop 桌面版：文件 → 脚本 → 浏览，选择 Photoshop_Export_Prism.jsx。
选择保存目录后，脚本复制文档，在临时副本中逐一隔离根层，导出整画布 PNG；保留底到顶的顺序并记录中文图层名、源尺寸。最后关闭临时副本，不修改原 PSD。
每次自动创建新的 PrismExport-... 文件夹，其中有 layers.json 和 layer-000.png 等。没有 layers.json 表示导出未完成，不要导入。
首版脚本使用 Photoshop ExtendScript；实际 Photoshop 尚未本机验收，建议先试几个简单图层。如果脚本无法运行，采用下面的手动方案。

手动方案：也可以自行全部导出完整画布 PNG，然后按**后景到前景**从 000 开始命名。五张天空先编号，例如 000-sky.dawn.png；其余如 005-tree.png。每张 PNG 都须同样尺寸，关闭“裁切图层/Trim Layers”。手动编号文件名用 ASCII。然后：
    py -3.13 index_png.py D:\ESP32\YourExport
它会在 PNG 目录生成 layers.json。不要在已有清单目录重复执行。

## 3. 场景工具

解压本 ZIP 到 D:\ESP32\prism-scene-studio-v04（也可放其他目录），安装依赖：
    py -3.13 -m pip install -r requirements.txt
双击 start-studio.cmd，或：
    py -3.13 studio.py

打开 layers.json，左边列表最上方为最前景，与 Photoshop 相同。右侧选择时段及天气、播放中和 UI 定位框。
选择图层后可编辑用途（sprite/sky/ui/skip）、角色、时段、天气、触发、运动及像素位移/周期，点击“应用所选图层设置”更新。
如果原图使用 920×920，所有 PNG 先缩小完整画布至 460×460，再按实际 alpha 边界裁剪，坐标自动计算；压缩图层不会丢失位置。缩放的抗锯齿边缘可能扩大约数像素，属于实际可见像素。
天空为不透明背景（可合入城堡等不动景物）；预览支持正常 alpha 叠加和精灵帧动画，不模拟 LVGL 真字体、引擎天气粒子、实际运动位移或真机帧率。

保存 scene-settings.json。再次从 PS 导出后，打开新的 layers.json，再“载入旧设置”，工具按唯一图层名称复用已有配置，坐标和层顺序仍然以新 PSD 导出为准。
点击生成主题包，选择一个输出父目录，工具创建 prism.storybook（可更改 theme ID），不覆盖已有文件夹。
当前引擎最多 32 个 sprite 实例、5 个天空，不同时间/天气的互斥图层不同时计入驻留缓存。2 MiB 默认/3 MiB 硬上限。工具检查 70 状态预算并拒绝越界或超限。
静态 sprite 为 1 帧；本工具动画 sprite 为 2–64 帧、1–10 FPS（引擎最多 1024 帧），使用当前引擎循环帧播放。可配置引擎 sway-x/sway-y 往返位移。该工具暂不编辑遮挡蒙版/自定义着色字段、骨骼或高级光照。

CLI：
    py -3.13 studio.py --project D:\ESP32\YourExport\layers.json --settings D:\ESP32\YourExport\scene-settings.json --out D:\ESP32\Themes\prism.storybook --report D:\ESP32\Themes\report.json
不带 --out 仅检查；不带 --settings 采用命名约定推导默认设置。

## 4. 模拟器

先确认两个仓库切换至 work/p1-4-2d5-streaming-assets（或后续兼容分支），已使用 --scene-engine 编译过。
把生成的主题目录复制到新的虚拟 SD 测试状态的 aster/themes 目录；已存在同 ID 时先备份旧版。
    cd D:\ESP32\prism-sim
    $state = Join-Path $PWD 'state\ps-scenes'
    $themes = Join-Path $state 'fakepod-s31\shared\sd\aster\themes'
    New-Item -ItemType Directory -Force $themes | Out-Null
    if (Test-Path "$themes\prism.storybook") { throw '已有主题，先备份' }
    Copy-Item 'D:\ESP32\Themes\prism.storybook' $themes -Recurse
    $fonts = Join-Path $state 'fakepod-s31\shared\sd\aster\fonts'
    New-Item -ItemType Directory -Force $fonts | Out-Null
    Copy-Item '.\state\desktop\fakepod-s31\shared\sd\aster\fonts\ui_*.cpfont' $fonts
    .\prism-desktop.cmd --wsl Ubuntu --profile fakepod-s31 --state $state --scene-theme prism.storybook --scene-cache-mib 2 --scene-minute 600 --scene-weather clear --scene-renderer 2d

主题需要更大缓存时经工具检查后将模拟器 --scene-cache-mib 设为对应值，不能超过 3。
本工具无需修改固件或模拟器代码；本机 Photoshop 实际导出、Windows GUI 与原生显示待测试。

## 5. 交给开发者

只需提供 PSD 原稿（可选）、完整 PrismExport 文件夹 ZIP（含 layers.json+所有 PNG）和 scene-settings.json（如果使用 GUI 配置过）及它引用的所有 clip.json/透明帧目录。保留相对目录结构，方便迁移。这样可复现你在 PS 里的位置、层级和选择条件，并继续增加动画，不必手写每一层的 x/y。

## 验证

- 15 项 Python 自动化测试通过（7 项静态原有测试、8 项动画测试，包含 60 帧双 bank 预算）。
- 实际使用 FFmpeg 编码合成 MP4，再抽取 12 帧；验证透明背景、图层内移动、循环时间、输出长度和源视频 SHA-256 不变。
- 使用 PrismOS d5 C 场景解析器（schema 2 双 bank 契约）校验真实输出清单、RGB565A8 长度、70 状态、角色变体选择和内存预算。
- Node JSX mock 验证原图层顺序、隐藏图层、Unicode 文件名与原稿状态还原。
- 未使用真实 H3 视频、未在 Windows Tk 界面及 Adobe Photoshop 现场运行，未在 S31 真机测量动画 FPS 或播放音乐时的资源竞争。这里仅是离线转换/打包工具的验收；配套 d.5 引擎另有 native CI，不代表 Windows Tk/Photoshop 或真机性能。

## v0.6：P1.4.2d.9 九时段 / 共用背景 / 时间轴
使用 PrismOS d.9+ 模拟器 core；无需改变 PSD 图层位置。推荐在 Photoshop 底层命名：

| 原始素材 | PS 图层名称 | 默认生效时间 |
|---|---|---|
| 01 | sky.dawn | 05:00 |
| 02 | sky.sunrise | 06:00 |
| 03、05 共用 | sky.morning | 07:30、13:30 |
| 04 | sky.noon | 11:00 |
| 06 | sky.evening | 16:30 |
| 07 | sky.dusk | 17:30 |
| 08 | sky.twilight | 18:30 |
| 09 | sky.night | 19:30 |

不用导出 sky.afternoon。打开 layers.json 后，新时段图层会自动选用九时段预设；
也可点击「时间轴」→「九时段预设」，修改各行时间、背景来源、RGB、着色强度、
夜间文字。关闭某行即不产生对应时段，最后一行跨午夜。背景相同只打包一次；
背景图路径可重复引用，时段和前景状态仍互相独立。预览滑杆覆盖一天 0–1439 分钟。
给树木、草地或人物选中「随时间轴着色」并应用图层设置（也支持 PS 名称 @lit=1）。
阴影只勾选晨曦到黄昏的七个白天时段；暮光和深夜不显示。白天/夜晚角色同一角色槽
和变体编号，分别勾选各自可见时段。旧五时段工程仍按原契约校验，旧设置可导入。
本版暂不实现连续背景交叉淡入淡出、真实日出日落服务，也未完成 Windows GUI/S31 真机验收。
