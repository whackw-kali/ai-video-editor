# 当前进度状态

最后更新：2026-04-27

这份文档用于在会话重启、换 AI 接手、或隔几天继续开发时，快速恢复上下文。

最近文档同步：
- `README.md` 已补全当前产品能力说明，并新增“核心工作流”“技术架构”两节，覆盖智能节奏优化、自动风格推荐、背景自适应配色、QA 自动修正与主流程模块分层。
- 已新增“值钱感视觉升级”文档基线，明确了视觉主路线、配色骨架、排版方案、三类卡片角色分工，以及真实视频截图验收法。
- 已新增“接手开发注意事项”文档基线，明确项目虚拟环境、WebUI 启动方式、端口占用处理、测试运行方式与交接节奏。
- “值钱感视觉升级”已开始第一轮实施：标题卡纵向强调条已移除，结构/步骤/对比/数据卡的顶部强调条已统一收掉，多个风格模板的卡面透明度已显著上调，整套视觉进一步向深色实底信息板收拢。
- “值钱感视觉升级”第二轮已开始：主题色正文层级已统一偏白灰系统，字幕 upcoming 色进一步压低，标题卡 / 结构卡 / 提示卡的留白和结论区间距已拉开，整体更接近包装稿而不是信息面板。

## 1. 当前总体状态

项目已从"基础自动加字幕/卡片"全面推进到"具备完整视觉层 + AI 直连 + 质检的可用产品原型"。

当前各层状态：

| 层次 | 状态 |
|------|------|
| 底层自动链路（Whisper + AI 生成） | ✅ 可用 |
| 触发卡时机与侧边（防剧透 / 手势对齐） | ✅ 经多轮修正，稳定 |
| 平台画布（youtube/douyin/wechat/instagram） | ✅ 目标画布直接渲染 |
| 卡片模板系统（21 个模板） | ✅ 完整 |
| 字体 preset 系统（5 套） | ✅ 完整 |
| 动效 preset 系统（15 个动效） | ✅ 完整 |
| 风格联动层（5 种风格） | ✅ 完整，已接入 WebUI |
| 自动风格推荐 | ✅ 已根据字幕语义 + 视频背景接入 |
| 背景自适应配色 | ✅ 已根据视频亮度/主色自动避撞色 |
| 自动模板匹配策略 | ✅ 含 AI hint 直连 |
| WebUI 全自动模式 | ✅ 完整，含快速重渲染 + 风格快切 |
| 卡片质量自检 | ✅ 生成后自动运行，已增强提示卡内容质量检查 |
| 结果页时间线预览 | ✅ 已接入自动结果页 |
| 字幕后处理 | ✅ 已接入过短碎段自动合并 |
| 人名/品牌词典纠错 | ✅ 已接入内置高价值实体词典 |
| 视频预处理（智能节奏优化） | ✅ 已接入主流程，可先删长静音/重说，再重算字幕与卡片 |
| 视觉体系（字幕/卡片/标题配色与排版） | ✅ 已完成三轮升级，知识风格已切到更实的编辑感面板 |
| 卡面高级化收口 | ✅ 已移除统一顶部透明光泽层，卡面改为实底，知识片头与提示卡已从玻璃感收成实心信息板 |
| 常见脏字幕清洗 | ✅ `歌颜/歌言 -> 格言` 已接入字幕后处理；脏答案残片会被 trigger 过滤 |

## 2. 已完成功能清单

### 2.1 底层识别链路

- Whisper 字幕转录（多模型可选）
- 可选视频预处理：智能节奏优化（长停顿 / 长静音 / 明显重说）
- 预处理后自动重转录剪后视频，保证后续 trigger / 字幕 / 卡片时机基于新时间线
- 切口可自动补轻转场，减少硬切口播的突兀感
- 常见错词修正（如 `歌颜/歌言 -> 格言`）
- 触发卡时间对齐（字幕关键词匹配 + 语义修正）
- 触发卡侧边判定（基于后续稳定手势）
- 防剧透保护（无可靠锚点时隐藏触发卡）
- 结构卡 / 触发卡重叠规避
- 人脸检测 + 手势检测驱动卡片位置

### 2.2 视觉模板系统

**卡片模板（21 个，位于 `assets/templates/cards/`）：**

| 模板名 | 适用场景 |
|--------|---------|
| `tech_clean` | 科技类结构卡（极简） |
| `tech_glass` | 科技类触发卡（玻璃质感） |
| `business_dark` | 商业通用深色 |
| `business_gold` | 商业触发卡（金色强调） |
| `knowledge_board` | 知识/步骤类黑板风 |
| `knowledge_light` | 知识类结构卡（浅色） |
| `quote_editorial` | 普通引用卡 |
| `quote_emotional` | 情绪金句（柔和圆角 + quote_build 动效） |
| `stats_bold` | 数据大字卡 |
| `steps_minimal` | 步骤流程卡 |
| `person_card` | 人物介绍卡（圆形徽章 + 副标题） |
| `company_card` | 公司/组织提示卡（企业身份与定位） |
| `concept_card` | 概念/术语提示卡（定义与结论） |
| `book_card` | 书名/著作提示卡（书名 + 要点） |
| `place_card` | 地点/地名提示卡（地点与说明） |
| `compare_card` | 对比卡（双列分隔线 + 双色强调） |
| `tech_hud` | 科技 HUD 风结构/提示卡 |
| `business_brief` | 商业简报风结构卡 |
| `knowledge_slate` | 知识板书风结构/提示卡 |
| `emotional_glow` | 情绪光晕风金句卡 |
| `podcast_note` | 播客笔记风注释卡 |

近期修正：
- `person_card` 已修复标题 / 副标题 / 正文的头部重叠问题
- 结构卡标题已支持多行换行与高度重算，不再按单行标题估高，避免标题压住正文
- 结构卡 `list` 样式标题与正文之间已额外拉开安全间距，避免首条 bullet 紧贴标题造成视觉重叠
- `trigger` 卡支持“后置手势补延长”：若明确手势晚于原结束时间，会自动延长到“稳定手势出现时间 + 约 2.5 秒”
- YAML / JSON 重载时会保留 `card_template_hint`，不再把 AI 指定的人物卡模板重新匹配掉
- 人物类 trigger 卡现在会在对齐字幕后，自动补一条“当前这次提到的具体内容”，不再只剩百科式人物简介
- 人物类 trigger 卡补全内容时，已过滤“什么 / 为什么 / 怎么样”这类问句，优先提取答案句并压缩成结论短语（例如 `延迟满足`，而不是 `张一鸣说什么`）
- 人物类 trigger 卡现在会优先整理成固定层次：`subtitle = 他是谁`，`items[0] = 这次视频正在讲的答案型内容`，避免把“哪些话 / 的理念”这类残句放到副标题
- `main.py` / `webui.py` / AI 生成解析链路都已统一接入人物卡上下文补全，不再只在单一路径里生效
- 提示卡开始向“通用实体卡”收敛：提示语中若有“这里 / 左边 / 右边 / 头顶 / 这个”等指向词，会提升该对象作为 trigger 卡的上下文权重
- 提示卡现会提取空间提示：`左边 / 右边 / 这里 / 我手这里 / 头顶 / 下边` 等语句会写入 trigger 卡空间提示，侧位判断可直接利用
- `头顶 / 上边 / 下边` 等空间提示现已进一步进入纵向布局，trigger 卡会倾向出现在更接近该口头指向的位置
- 提示卡答案行现在会作为单独的高亮结论行绘制在卡片底部，不再只是普通 bullet
- 提示卡答案行现已不限于人物卡，普通实体 trigger（公司/概念/产品等）也会抽取答案并在底部高亮展示
- 提示卡模板已进一步分化：人物 / 公司 / 概念 / 书名 / 地点开始拥有不同模板与视觉标识，不再都共享同一套触发卡骨架
- 标题卡已增加半透明背景板和对比度保护，小描述不再直接裸压在亮背景视频上
- trigger 卡的出现时机已更偏向“首次明确提到实体”的时刻，避免被后续解释句拖晚数秒
- 字幕、卡片、标题的配色已统一成更保守的专业配色体系，不再使用高冲突的硬 cyan / 紫色倾向
- 字幕 KTV 高亮、即将出现文本、卡片主题色现在都从风格 preset 驱动，可随 `tech / business / knowledge / emotional / podcast` 联动切换
- `auto` 风格现已真正生效：会先结合字幕语义和视频背景亮度/色温/饱和度，推荐更合适的 `tech / business / knowledge / emotional / podcast`
- 风格推荐结果会同步影响 AI 生成指令、模板匹配、结果页展示与 CLI 输出，不再只是 WebUI 中的占位选项
- 背景自适应配色已接入：会抽样视频背景主色、亮度和饱和度，自动调整字幕高亮色、upcoming 色、字幕底条透明度和卡片品牌色，避免与视频背景过近导致看不清
- `VideoProcessor` 现支持优先读取背景自适应生成的 `adaptive_brand_color`，在未手动指定品牌色时自动用于卡片强调色
- 圆角 / 青春风标题卡的中文字体回退已修正，避免在 `podcast / youth` 风格下把中文大标题渲染成一排占位横条
- 背景自适应现已进一步作用到卡片面板与文字层级：亮背景下会自动加深卡片底板、提亮标题/正文，减少右侧亮窗帘等场景下“发灰看不清”的问题
- 自动风格推荐已重新校准语义权重：`思维 / 理念 / 名言 / 人物 / 文章` 等知识型内容不再轻易被口语词 `今天 / 分享 / 聊` 带偏成 `podcast`
- 卡片已新增统一“高级表面语言”：阴影、内高光、双层边框、顶部强调条，结构卡与提示卡的质感和角色区分更明显
- 标题卡已升级为更强舞台感的展示样式：更厚重的舞台面板、更清晰的焦点区和更稳定的小描述承载区
- 五套风格资产已明显拉开：`tech / business / knowledge / emotional / podcast` 现在不仅换色，也会联动不同的字幕条气质、卡片宽度/圆角/透明度、标题卡尺度和默认模板语言
- 五套风格现在还绑定了各自更专属的模板和动效，不再大量复用同一批基础卡型
- `knowledge` 风格已进一步升级为更强的“知识编辑 / 栏目包装”语言：标题卡使用更厚重的实心片头板，结构卡 / 提示卡改为更深更实的信息板，不再保留明显的玻璃感透底
- 标题卡装饰语言已从“顶部透明长条”改为“左侧短强调条 + 标签胶囊 + 实心面板”，避免亮背景下与窗帘/木床纹理融合
- `person_card` 的顶部强调条已移除，只保留人物徽章，避免左上角人物徽章与顶部强调色视觉连片
- 卡片与标题面板统一移除了外投影阴影，卡面改为更干净的实心信息板，减少“廉价阴影”观感
- WebUI 新增“智能节奏优化 / 切口转场修复”选项，放在视频处理前生效；支持 `关闭 / 自然 / 紧凑`
- WebUI 结果页现在会明确展示“智能节奏优化”实际处理结果：若有裁剪会显示删静音/删重复/压缩时长，若无变化也会明确反馈“无需裁剪”
- WebUI 中当“智能节奏优化 = 关闭”时，“切口转场修复”会自动变为不可操作，避免让用户误以为仍会生效
- 自动结果在跑质检前，会先自动修正常见问题：补全部分 trigger 答案行、把过短 trigger 时长延长到安全值、拉开字幕高亮色与 upcoming 色的距离
- trigger 内容补全已进一步收紧：`就在我手里 / 在这里 / 这边` 等指向语，以及 `本次视频引用其… / 聚焦其… / 探讨其…` 这类泛描述，不再允许落成答案行；会优先回退到真正的结论项
- 人物/实体 trigger 的首次明确提及已补强回归测试，像 `我们要说的是毛泽东` 这类句式会优先锁定首次提及时刻，而不是被后续问句拖晚
- CLI 新增 `--preprocess` 与 `--preprocess-transition`，可在命令行直接启用同一套节奏优化逻辑
- `scan_highlight` 已支持中文友好的逐字扫光：中文按单字扫光，英文/数字按词扫光，不再只按空格切词
- 卡片 QA 已新增提示卡内容质量检查：可提前发现“缺少答案行”“答案仍像问句”“低质量残片词”“人物卡缺少身份副标题”等问题
- 卡片 QA 已开始覆盖视觉层静态检查：可提示“字幕高亮色与 upcoming 色过近”“upcoming 颜色过亮”“高亮色过于接近正文白色”等配色风险

**字体 preset（5 套，位于 `assets/fonts/presets/`）：**
`tech` / `business` / `education` / `emotional` / `youth`

**动效 preset（15 个，位于 `assets/animations/presets/`）：**

| 动效名 | 效果 |
|--------|------|
| `soft_fade` | 柔和淡入淡出 |
| `directional_slide` | 从侧边滑入 |
| `pop_bounce` | 从下方弹出 |
| `quote_drift` | 引用卡飘入 |
| `stats_pulse` | 数据卡脉冲 |
| `stagger_list` | 列表项逐条延迟入场（0.13s/项） |
| `number_roll` | 数字从 0 滚动到目标值（0.9s） |
| `mask_reveal` | 从左到右遮罩擦入（0.45s） |
| `quote_build` | 引用卡标题先出、正文延迟 0.3s 淡入 |
| `scan_highlight` | 扫光从左到右逐词点亮标题（0.9s） |
| `tech_signal` | 科技信号式擦入 |
| `business_glide` | 商务简报式平滑滑入 |
| `knowledge_unfold` | 板书展开式入场 |
| `emotional_bloom` | 情绪卡柔和绽放 |
| `podcast_drift` | 播客卡轻漂浮入场 |

**风格联动（5 种，位于 `assets/templates/styles/`）：**
`tech` / `business` / `knowledge` / `emotional` / `podcast`
每种风格绑定：模板族 + 字体 preset + 动效 preset + 字幕高亮色 + upcoming 色

### 2.3 视觉与排版体系

这一轮已对“卡片 / 标题 / 字幕”做统一的视觉校准，目标是减少颜色打架、层级混乱和信息拥挤。

**配色原则：**
- 结构卡使用偏克制的深底 + 中低饱和描边，避免和字幕高亮抢注意力
- 触发卡保留风格色，但高亮色统一压低荧光感，减少对视频主体的污染
- 字幕采用“三层文字”体系：
  - spoken：近白色，保证基础可读性
  - highlight：随风格变化的主题强调色
  - upcoming：低饱和灰蓝/灰绿/灰粉，避免提前抢视线
- `emotional` 风格已刻意削弱紫色偏置，改为更成熟的暖玫瑰色体系

**排版原则：**
- 卡片宽度、内边距、圆角、标题字号统一回收，避免过满、过挤
- 字幕条高度、上下留白、行距已重新平衡，长句时更稳
- 人物卡头部单独留出标题区、徽章区和副标题区，避免人物名压到正文
- 标题卡 `big title` 与说明文的比例重新收敛，避免“标题太炸、说明太弱”

### 2.4 自动模板匹配

- `src/utils/template_matcher.py` 按卡片语义自动分配模板
- 支持家族识别：`data / quote / step / person / compare / company / default`
- **AI hint 直连**：AI 输出的 `card_template_hint` 字段优先级高于自动匹配
- AI Prompt（`AUTO_SYSTEM_PROMPT`）已内置 12 个模板名的使用说明和示例

### 2.5 WebUI 全自动模式

**主流程（一键完成）：**
1. 上传视频 → Whisper 转录字幕
2. AI 全自动分析 → 生成两层信息卡 YAML
3. 触发卡时间对齐 + 侧边判定
4. 自动模板匹配（或采用 AI hint）
5. 应用风格联动 → 渲染输出视频

**用户控件（全自动模式左列，始终可见）：**
- 输出平台 / 视觉风格 / 品牌主色 / 自动策略强度 / AI API Key
- 高级设置（折叠）：AI 服务商 / Whisper 模型 / 语言 / 卡片密度 / 表达强度

**快速重渲染（跳过 Whisper + AI，节省 60~120s）：**
- 生成后修改偏好 → 点"按当前偏好重生成"
- `state_subtitles`（gr.State）和 `state_yaml`（gr.State）缓存上次结果

**结果页：**
- 结果摘要 HTML 卡（风格徽章、平台、卡片数、字幕数、文件大小）
- 迷你时间线预览：按 `标题卡 / 结构卡 / 提示卡` 三层展示整条视频的卡片分布与时长
- 5 个风格快切按钮（科技/商业/知识/情绪/播客），复用缓存直接重渲染
- 卡片 JSON 展示区 + 一键导入手动编辑区
- 当选择 `auto` 风格时，结果摘要会展示推荐原因与背景自适应后的强调色

**启动体验：**
- `webui.py` / `main.py` 入口已增加缺依赖提示
- 当用户误用系统 Python 而不是项目 `venv` 时，会直接提示改用 `./venv/bin/python ...`、`source venv/bin/activate` 或 `start_webui.command`
- WebUI 端口现支持 `GRADIO_SERVER_PORT` / `GRADIO_SERVER_NAME` 环境变量，且已兼容新版 Gradio 的 `theme/css` 启动方式

### 2.6 卡片质量自检（card_qa）

文件：`src/utils/card_qa.py`

每次 `auto_process_video` 和 `auto_rerender_video` 完成后自动运行，结果附加在状态栏。

检测项：
- 卡片数量（过少 / 过多 / 为零）
- 标题长度（> 20 字警告）
- 要点长度（> 30 字提示）
- 触发卡缺少 `trigger_keyword`
- 提示卡缺少答案行
- 提示卡答案仍像提问句
- 提示卡答案像低质量残片 / 转录碎片
- 人物卡缺少“他是谁”的副标题
- 字幕高亮色与 upcoming 色过近
- upcoming 颜色过亮
- 高亮色过于接近正文白色
- 时间区间无效（end ≤ start）
- 结构卡/触发卡持续时间过短
- 同层卡片时间重叠 > 0.5s
- 卡片时间超出视频范围

输出：0~100 质量评分 + 分级问题报告（❌错误 / ⚠️警告 / ℹ️提示）

### 2.7 测试覆盖

| 测试文件 | 覆盖内容 |
|---------|---------|
| `tests/test_side_logic.py` | 触发卡侧边锁定逻辑 |
| `tests/test_trigger_alignment.py` | 时间对齐 |
| `tests/test_output_platform.py` | 平台画布尺寸 |
| `tests/test_animation_presets.py` | 动效 preset 加载 |
| `tests/test_card_templates.py` | 模板加载与字段 |
| `tests/test_style_presets.py` | 风格 preset 加载 |
| `tests/test_style_recommender.py` | 自动风格推荐与背景自适应 |
| `tests/test_template_matcher.py` | 自动模板匹配路由 |
| `tests/test_webui_auto_preferences.py` | WebUI 偏好开关 |

所有测试使用 `python tests/test_xxx.py` 直接运行（不需要 pytest）。

## 3. 当前未完成 / 已知边界

### 3.1 Whisper 转录质量

- 人名 / 品牌 / 外文词转录偏差时，触发卡时间对齐可能不准
- 当前策略：无可靠锚点时隐藏 trigger 卡（宁可少出，不提前泄密）
- 这是**刻意保留的保守策略**，不是 bug

### 3.2 字幕后处理（已部分完成）

- 过短字幕段自动合并已实现，默认会合并彼此停顿极短的碎段，减少 trigger 对齐被切碎字幕带偏
- 已接入一版内置高价值实体词典，但仍未做到行业级完整词库

### 3.3 自动风格推荐边界

- 当前自动风格推荐返回单一最佳候选，尚未在 UI 中展示 Top 2 / Top 3 备选
- 背景自适应目前基于整条视频抽样的主色 / 亮度画像，还没有按镜头段落逐段改配色

### 3.4 卡片渲染细节

- `compare_card` 已升级为“列头 + 多行对比项”布局，支持类似 `指标：A | B` 的多行对比；更复杂的表格式比较仍未支持
- `person_card` 已实现人物徽章 + 副标题 + 明细项布局；若 AI 未单独填写 `subtitle`，渲染器会优先使用首条 `items` 作为副标题
- 标题卡 / 结构卡 / 提示卡顶部横向透明装饰条已收成短实色标记，避免与真实背景融在一起
- 触发卡右上角关键词胶囊已收进卡片内部，避免与上方结构卡发生视觉重叠
- 人物提示卡已去掉顶部短色条，仅保留人物徽章，避免左上角颜色连成一块
- trigger / structure 卡统一表面已从“透明光泽玻璃条”收敛成更实的高级信息板，避免顶部透明发灰
- 人物 / 通用 trigger 卡会过滤 `本次视频展示其...`、`歌言就` 这类泛话或脏片段，优先保留真实答案行
- 现有视觉体系已经完成两轮升级，但如果继续扩更多模板，还要继续补风格资产和样式 QA

## 4. 推荐下一步

按价值从高到低：

1. **自动风格推荐继续增强**：在 UI 中展示 Top 2 / Top 3 候选，并支持“一键改用候选风格”快速重渲染
2. **字幕后处理继续增强**：扩充行业词库 / 项目自定义词库，进一步提升 trigger 对齐精度
3. **视觉 QA 自动化**：继续增加“字幕高亮与卡片主题色冲突”“浅色视频场景对比度不足”“标题卡小字对比度风险”等规则检查

## 5. 关键文件索引

| 文件 | 职责 |
|------|------|
| `webui.py` | Gradio WebUI，全自动模式主流程 |
| `src/video_processor.py` | 视频帧渲染主循环 |
| `src/infocard/card_renderer.py` | 所有卡片样式绘制（list/quote/stats/steps/highlight） |
| `src/infocard/card_data.py` | InfoCard / TitleCard 数据结构 |
| `src/infocard/card_config_loader.py` | YAML/JSON → InfoCard 解析 |
| `src/infocard/template_registry.py` | 模板 YAML 自动发现加载 |
| `src/ai_generator/card_generator.py` | AI 生成 + 解析（含 card_template_hint）|
| `src/ai_generator/trigger_time_aligner.py` | 触发卡时间对齐 |
| `src/utils/animation.py` | AnimationEngine（所有动效计算） |
| `src/utils/template_matcher.py` | 自动模板路由策略 |
| `src/utils/style_presets.py` | 风格 preset 加载 |
| `src/utils/style_recommender.py` | 自动风格推荐 + 背景自适应配色 |
| `src/utils/card_qa.py` | 卡片质量自检 |
| `assets/templates/cards/` | 12 个卡片模板 YAML |
| `assets/templates/styles/` | 5 个风格 YAML |
| `assets/animations/presets/` | 10 个动效 YAML |
| `assets/fonts/presets/` | 5 个字体 YAML |

## 5.1 环境与接手约束

- 项目标准虚拟环境：`/Users/june/claudeMov/ai-video-editor/venv`
- 推荐运行方式：优先使用 `venv/bin/python`，不要默认使用系统 Python
- WebUI 默认端口：`7860`
- 如果端口占用：优先使用 `GRADIO_SERVER_PORT=7861 ...` 方式换端口
- 测试运行方式：以 `venv/bin/python tests/test_xxx.py` 为准，不要假设是标准 pytest 项目
- 视觉相关改动必须做真实视频截图验收，不能只看测试通过

## 6. 最近重要提交（最新在前）

```
4d05e01  feat: card QA module + AI template hint integration
70bf37b  feat: complete template & animation asset set
21e58bc  feat: add mask_reveal + quote_build; person_card + compare_card; simplify auto mode UI
d893131  feat: result page - summary card + style quick-switch buttons
52c61ef  feat: fast re-render + stagger_list / number_roll animation presets
```

## 7. 新 AI 接手时的快速指令

直接把下面这段给新 AI：

> 先阅读 `docs/STATUS.md` 和 `docs/AI_EXECUTION_BACKLOG.md`。
>
> 当前状态：底层触发链路稳定，视觉模板/动效/风格联动完整，WebUI 全自动模式可用。
>
> 已有 21 个卡片模板、15 个动效 preset、5 个风格，全部通过 YAML 文件定义，自动加载，无需手动注册。
>
> AI 生成卡片时可直接输出 `card_template_hint` 字段指定模板，优先级高于自动匹配。
>
> 生成后自动运行质检（`src/utils/card_qa.py`），结果显示在 WebUI 状态栏。
>
> **不要破坏的行为**：
> - trigger 防剧透保护（无锚点时不出现）
> - trigger 时间对齐逻辑
> - 平台画布直接渲染（不是后裁切）
> - 所有 `tests/test_*.py` 均应通过
>
> 建议下一步：字幕后处理 / compare_card 渲染实现 / scan_highlight 中文分词优化 / 时间线预览。
