# 当前进度状态

最后更新：2026-04-27

这份文档用于在会话重启、换 AI 接手、或隔几天继续开发时，快速恢复上下文。

## 1. 当前总体状态

项目已经从”基础自动加字幕/卡片”推进到”具备自动识别链路的可用原型”。

目前状态可以概括成：

- 底层自动链路：基本可用
- 触发卡时机与侧边：已经过多轮修正
- 平台适配：已从”后裁切”改为”目标画布直接渲染”
- 产品化方向：已落文档
- 视觉模板系统：模板 / 字体 / 动效 / 风格联动 / 自动模板匹配 / WebUI 简化入口基础层已完成
- **快速重渲染**：重生成时跳过 Whisper + AI，只重跑视觉渲染层（节省 60~120 秒）
- **动效扩充**：新增 stagger_list（列表项逐条延迟出现）、number_roll（数字从 0 滚动）

## 2. 已完成

### 2.1 自动触发与时机

已完成：

- 结构卡 / 触发卡双层机制
- 基于字幕提及的触发卡时间对齐
- 基于语义提示的时间修正
- 基于后续稳定手势的触发卡左右判定
- 防剧透保护：没有可靠字幕锚点时，触发卡先不出现

关键目标：

- 避免“还没说到，卡片先出来”
- 避免“明明有后续手势，但卡片锁错边”

### 2.2 布局与画面

已完成：

- 结构卡 / 触发卡重叠规避
- 触发卡独立前景区布局
- 多平台输出画布支持：
  - `youtube`
  - `douyin`
  - `wechat`
  - `instagram`

重要变化：

- `output_platform` 现在真实影响渲染画布与布局
- 不再是先横屏排版、最后再 ffmpeg 裁切

### 2.3 测试与验证

已有测试：

- `tests/test_side_logic.py`
- `tests/test_trigger_alignment.py`
- `tests/test_output_platform.py`
- `tests/test_pipeline.py`

这些测试覆盖：

- 触发卡侧边逻辑
- 触发时间对齐
- 平台画布尺寸
- 基础渲染流程

### 2.4 产品化文档

已完成文档：

- `README.md`
- `docs/PRODUCT_STRATEGY.md`
- `docs/PRODUCT_AUTOMATION_PRD.md`
- `docs/AI_EXECUTION_BACKLOG.md`

## 3. 当前未完成

### 3.1 视觉层短板

已完成基础层：

- 卡片模板系统底座
- 字体 preset 系统底座
- 动效 preset 系统底座

已新增动效：

- `stagger_list`：列表项逐条延迟出现（每项间隔 0.13s，各自独立淡入）
- `number_roll`：数字从 0 滚动到目标值（1 秒 ease-out 滚完）

已完成：

- 结果页重构：结果摘要 HTML 卡（风格徽章、平台、卡片数、字幕数、文件大小）
- 风格一键快切：5 个快切按钮（科技/商业/知识/情绪/播客），复用缓存跳过 Whisper + AI

已完成：

- 结果页重构：结果摘要 HTML 卡（风格徽章、平台、卡片数、字幕数、文件大小）
- 风格一键快切：5 个快切按钮（科技/商业/知识/情绪/播客），复用缓存跳过 Whisper + AI
- 首页输入收敛：核心 5 参数前置（平台/风格/品牌色/策略/AI Key），技术参数折叠进"高级设置"

视觉层仍有提升空间：

- 丰富模板资产（更多卡片样式变体）
- 丰富动效资产（更多动效 preset）

### 3.2 自动识别仍有边界

已知边界：

- 某些人名 / 品牌 / 外文词，如果 Whisper 转录偏差较大，可能无法稳定校正
- 当前策略在识别不到可靠字幕锚点时会选择“隐藏 trigger 卡”，以防剧透
- 这意味着：宁可少出，也不提前泄密

这是当前刻意保留的保守策略，不是 bug。

## 4. 当前建议的下一步

下一轮开发建议只做一件大事：

> 开始做更高阶的结果页与偏好重生成体验

原因：

- 当前自动链路已经可用
- 模板、字体、动效、风格联动、自动模板匹配、WebUI 简化入口六层已经具备基础能力
- 下一步最值钱的是把“生成结果后的二次调优”做得更顺手

当前已完成的模板 / 字体 / 动效底座范围：

- `InfoCard.template` 字段已接入数据结构与配置加载
- 已新增模板注册表 `src/infocard/template_registry.py`
- 已提供首批模板定义 `assets/templates/cards/*.yaml`
- 渲染器已开始按模板覆盖 surface / spacing / badge / style 细节
- 已新增字体 preset 注册表 `assets/fonts/presets/*.yaml`
- 卡片模板现在可绑定 `font_preset`，影响标题/正文/数字的字体系
- 已新增动效 preset 注册表 `assets/animations/presets/*.yaml`
- 卡片模板现在可绑定 `animation_preset`，结构卡 / 触发卡 / 标题卡可自动带不同出场语言
- 已新增风格 preset 注册表 `assets/templates/styles/*.yaml`
- CLI / WebUI 已开始支持显式选择整片风格
- 已新增自动模板匹配策略层，`auto` 模式下也会按卡片语义分配模板
- WebUI 全自动模式已开始引入“卡片密度 / 表达强度 / 自动策略”三类高价值偏好开关
- WebUI 全自动模式现在会展示本次生成的卡片 JSON，并可一键导入手动编辑区做二次微调
- WebUI 全自动模式已增加“按当前偏好重生成”入口，便于生成后快速出下一版
- 下一步重点是把结果页重生成继续扩展成“切换偏好后快速出多版”的二次调优流

## 5. 推荐接手顺序

新的 AI / 工程师接手时，建议顺序：

1. 阅读本文件
2. 阅读 `docs/AI_EXECUTION_BACKLOG.md`
3. 查看以下核心代码：
   - `src/video_processor.py`
   - `src/ai_generator/trigger_time_aligner.py`
   - `src/subtitle/whisper_transcriber.py`
   - `src/infocard/card_renderer.py`
4. 再决定是继续做自动链路，还是开始视觉模板层

## 6. 当前优先级

P0：

- 保持现有 trigger 自动时机 / 防剧透逻辑稳定
- 不要破坏平台画布渲染

P1：

- WebUI 简化入口

P2：

- 丰富模板资产
- 丰富动效资产

P3：

- WebUI 高层偏好开关整理
- 自动模板匹配

## 7. 最近重要提交

用于快速定位最近阶段的里程碑：

- `b02fef5` `feat: improve trigger timing and gesture-driven card placement`
- `74e48a0` `fix: avoid spoiler trigger cards and honor platform layouts`
- `9d6004b` `docs: add product strategy and automation roadmap`
- `de2aaa3` `feat: add card template foundation`
- `b341be9` `feat: add font preset foundation`
- `a6bd6be` `feat: add animation preset foundation`

## 8. 重启会话时可直接复用的提示

如果要让新的 AI 快速接手，可以直接给它这段指令：

> 先阅读 `docs/STATUS.md` 和 `docs/AI_EXECUTION_BACKLOG.md`。  
> 当前自动触发、手势侧边、防剧透、平台画布都已基本可用。  
> 模板 / 字体 / 动效 / 风格联动基础层已经接上。  
> 下一步优先做自动模板匹配和 WebUI 简化入口，不要先大改底层触发逻辑。  
> 修改时注意不要破坏 `tests/test_side_logic.py`、`tests/test_trigger_alignment.py`、`tests/test_output_platform.py` 的行为。
