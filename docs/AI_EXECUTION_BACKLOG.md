# AI 实施清单

这份文档面向后续接手开发本项目的 AI / 工程师。

目标不是讲概念，而是给出可直接落地的任务拆分。

## 0. 总原则

实现时必须遵守：

1. 默认全自动，人工只做加分
2. 不要让普通用户先接触底层配置
3. 新能力优先通过“策略层 + 模板层 + 风格层”接入
4. 不要轻易破坏现有的自动触发、手势锁边、防剧透保护

## 1. 当前系统事实

当前项目已经具备这些能力：

- `structure` / `trigger` 两层卡片
- trigger 时间对齐：基于字幕真实提及 + 语义提示
- trigger 侧边判断：基于后续稳定手势
- 防剧透保护：没有可靠字幕锚点时，触发卡先不出现
- 平台画布：`youtube / douyin / wechat / instagram`

后续工作应建立在这些能力上，不要回退到固定时间写死方案。

## 2. V1 执行顺序

推荐顺序：

1. 模板系统底座
2. 字体系统底座
3. 动效系统底座
4. 风格联动层
5. WebUI 简化入口
6. 自动模板匹配

当前进度标记：

- [x] 模板系统底座
- [x] 字体系统底座
- [x] 动效系统底座
- [x] 风格联动层
- [x] WebUI 简化入口
- [x] 自动模板匹配
- [x] 快速重渲染（重生成跳过 Whisper + AI，节省 60~120s）
- [x] 动效扩充：stagger_list（列表项逐条入场）/ number_roll（数字滚动）
- [x] 结果页重构：结果摘要卡 + 风格一键快切（5 个快切按钮复用缓存）
- [x] WebUI 全自动模式首页收敛：核心参数前置，技术参数折叠进高级设置
- [x] 新增卡片模板资产：person_card（人物卡）+ compare_card（对比卡），匹配策略已接入
- [x] 新增动效 preset：mask_reveal（遮罩擦入）+ quote_build（引用正文延迟淡入）
- [x] 补全缺失模板资产：business_gold / knowledge_light / quote_emotional / tech_clean，并更新风格联动
- [x] 新增动效 preset：scan_highlight（逐词扫光，AnimationEngine + 渲染器均已接入）
- [x] AI Prompt 升级：输出 card_template_hint 字段，parse_to_cards 自动提升为 template，优先级高于自动匹配
- [x] 卡片质量自检（card_qa）：数量/标题/时间/重叠检测，0~100 评分，生成后自动展示在状态栏

**以上所有项目均已完成（2026-04-26）。**

未来可继续推进的方向：

- [x] 字幕后处理：过短字幕段自动合并，减少 trigger 对齐被切碎字幕带偏
- [x] 字幕后处理继续增强：已接入一版内置人名/品牌/术语词典
- [x] 字幕后处理继续增强：支持项目自定义词库（webui.py 高级设置中增加词库文件上传，.txt/.yaml 均支持，自动合并到术语修正链路）
- [x] compare_card 渲染实现：`card_renderer` 已支持真正的双列对比布局，person_card 也已接入专属人物卡布局
- [x] compare_card 复杂布局升级：支持 A/B 标题 + 多行指标，而不仅是短文本双栏
- [x] person_card 头部布局修复：标题 / 副标题 / 正文间距已拉开，避免重叠
- [x] 结构卡标题换行修复：标题支持多行换行与高度重算，避免压住正文
- [x] 结构卡标题留白修复：`list` 结构卡标题和首条正文间增加安全间距，避免视觉重叠
- [x] trigger 后置手势补延长：若手势晚于原结束时间，会自动延长到“稳定手势出现时间 + 约 2.5 秒”
- [x] card_template_hint 文件重载修复：YAML / JSON 重新加载时保留 AI 指定模板
- [x] 人物触发卡上下文补全：在人物身份介绍外，自动补一条当前语境下“这次提到的具体点”
- [x] 人物触发卡答案化：过滤问句型上下文，优先提取答案句并压缩成结论短语，避免卡片重复视频提问
- [x] 人物触发卡层级整理：优先输出 `subtitle=身份`、`items[0]=答案型内容`，并在 `main.py / webui.py / AI 解析链路` 全量生效
- [x] 提示卡答案行高亮：将 trigger 卡的答案单独作为底部高亮结论行展示，而不是混在普通 bullet 里
- [x] 通用 trigger 答案化：公司/概念/产品等非人物 trigger 卡也支持答案提取与底部高亮答案行
- [x] 提示卡视觉分化：新增 company / concept / book / place 模板，自动模板匹配已接入
- [x] 空间提示提取：`左边 / 右边 / 这里 / 我手这里 / 头顶 / 下边` 等空间语会作为 trigger 卡的侧位提示输入渲染链路
- [x] 空间提示纵向落位：`头顶 / 上边 / 下边` 不再只影响语义理解，而是直接影响 trigger 卡的纵向布局
- [x] 标题卡对比度保护：增加背景板与更高对比度的小字样式，解决亮背景上难读的问题
- [x] 卡片表面收口：移除统一顶部透明光泽层，trigger 卡不再被强压到 `0.80` 透明度，亮背景下发灰问题明显缓解
- [x] 顶部装饰条收口：标题卡 / 结构卡 / 提示卡顶部长透明条已改成短实色标记，避免与真实背景融合
- [x] 脏答案与脏字幕清洗：`歌颜/歌言 -> 格言` 已进 Whisper 后处理；`歌言就` / `本次视频展示其...` 这类泛话不再进入 trigger 答案行
- [x] trigger 首次提及优先：出现时间更贴近实体首次明确提及，避免被后续语义窗口拖晚
- [x] 指向词权重提升：`这里 / 左边 / 右边 / 头顶 / 这个` 等指向词会提升对象作为 trigger 卡上下文的可信度
- [x] 视觉体系第一轮统一：字幕 spoken / highlight / upcoming 三层配色已风格化；卡片、标题、字幕的字号、留白、边框和对比度已重新收敛
- [x] 视觉体系第二轮升级：统一阴影、内高光、双层边框、顶部强调条和更强的标题卡舞台感
- [x] 五套风格资产差异化：字幕条气质、卡片宽度/圆角/透明度、标题卡尺度和默认模板语言已明显拉开
- [x] 五套风格专属模板与动效：tech_hud / business_brief / knowledge_slate / emotional_glow / podcast_note + 对应专属动效已接入
- [x] 自动风格推荐：`auto` 会根据字幕语义 + 视频背景亮度/色温/饱和度推荐最合适的风格
- [x] 背景自适应配色：会根据视频背景主色与亮度自动调整字幕高亮色、upcoming 色、字幕底条透明度与卡片强调色
- [x] 自动风格推荐校准：知识型“思想 / 名言 / 理念 / 人物”视频不再被口语开场词轻易误判成 `podcast`
- [x] 背景自适应扩展到卡片层：亮背景下自动加深卡片面板并提亮正文层级，减少右侧亮底场景的灰化问题
- [x] 青春/播客风标题卡中文回退修复：避免 `rounded` 字体候选顺序导致中文标题渲染成横条占位符
- [x] scan_highlight 中文分词优化：按字/词切分代替空格切分，使扫光在中文中自然
- [x] 卡片时间线预览：结果页展示卡片在视频时间轴上的分布（HTML/SVG 可视化）
- [x] Whisper 转录优化：词级时间戳（word_timestamps=True 默认开启），trigger_time_aligner 通过 _build_word_windows() 精确定位词级提及时刻
- [x] 视觉 QA 自动化：新增三项背景感知检查——高亮色与视频背景主色冲突（HIGHLIGHT_CLASHES_WITH_BG）、浅底视频字幕底条透明度不足（SUBTITLE_BAR_TOO_TRANSPARENT）、浅底视频下高亮色 WCAG 对比度不足（HIGHLIGHT_LOW_CONTRAST_ON_BRIGHT_BG）；run_card_qa 新增 background_profile 参数，webui 两处调用已接入
- [x] 自动风格推荐继续增强：recommend_style_preset 返回 Top3 候选（含得分与命中关键词），结果页展示🥇/🥈/🥉推荐卡，可配合快切按钮一键对比
- [x] 卡片 QA 内容质量增强：可提前发现 trigger 缺少答案行、答案像问句、答案残片词、人物卡缺少身份副标题

已完成前置基础：

- [x] trigger 自动对齐
- [x] trigger 防剧透保护
- [x] 手势侧边自动锁定
- [x] 平台画布真实生效
- [x] 微信视频号平台支持

## 3. 任务拆分

## A. 模板系统

目标：

- 让卡片样式不再只靠 `style=list/highlight/...` 这种薄层枚举
- 支持完整模板定义

建议实现：

1. 增加模板定义目录
   - `assets/templates/cards/`
   - 每个模板一个 `yaml/json`

2. 每个模板至少定义：
   - 标题布局
   - 正文布局
   - 边框/圆角/阴影
   - 背景层级
   - 标签样式
   - 数字/引用/步骤专属规则

3. `InfoCardRenderer` 支持：
   - 模板解析
   - 按模板渲染
   - 默认回退

建议首批模板：

- tech_clean
- tech_glass
- business_dark
- business_gold
- knowledge_light
- knowledge_board
- quote_editorial
- quote_emotional
- stats_bold
- steps_minimal
-人物卡模板
- 对比卡模板

## B. 字体系统

目标：

- 字体从单个 font 变成“整套字体方案”

建议实现：

1. 新建字体 preset 配置
   - 标题字体
   - 正文字体
   - 数字字体
   - 字重
   - 字距
   - 行距

2. Renderer 层统一从字体 preset 读取

3. 支持整片级切换，而不是逐张卡片单独设置

建议首批 preset：

- tech
- business
- education
- emotional
- youth

## C. 动效系统

目标：

- 让结构卡和触发卡拥有更丰富的出场语言

建议实现：

1. 在 `AnimationEngine` 之上增加 animation preset
2. 区分：
   - 结构卡动效
   - 触发卡动效
   - 列表项出现动效
3. 支持时间轴内的多阶段动效：
   - 标题先入
   - 正文后入
   - 列表逐条出现

建议首批动效：

- soft_fade
- directional_slide
- pop_bounce
- mask_reveal
- stagger_list
- scan_highlight
- number_roll
- quote_build

## D. 风格联动层

目标：

- 用户切一个“风格”，整片自动联动

建议新增风格对象：

- 绑定模板族
- 绑定字体 preset
- 绑定配色
- 绑定动效族
- 绑定字幕高亮色

建议首批风格：

- 科技
- 商业
- 知识
- 情绪
- 播客

## E. WebUI 简化

目标：

- 让主流程真的适合普通用户

建议改动：

1. 把首页输入控制在：
   - 视频
   - 平台
   - 风格
   - 品牌色
   - 自动策略强度

2. 把高级参数折叠进“高级编辑”

3. 结果页增加：
   - 风格切换
   - 卡片密度切换
   - 表达强度切换
   - 自动生成结果一键导入手动编辑区

## F. 自动模板匹配

目标：

- 系统根据卡片语义自动选模板，而不是全部走同一套样式

建议匹配规则：

- 人物 → 人物卡模板
- 数据 / 数字 → stats
- 步骤 / 第一第二第三 → steps
- 金句 / 观点 → quote
- 章节总结 → list / highlight

后续可升级成 AI 直接输出 `card_template_hint`

## 4. 具体文件建议

推荐优先查看 / 修改：

- `src/infocard/card_renderer.py`
- `src/utils/animation.py`
- `src/video_processor.py`
- `src/ai_generator/card_generator.py`
- `webui.py`

新增目录建议：

- `assets/templates/cards/`
- `assets/templates/styles/`
- `assets/fonts/presets/`

## 5. 必须保留的行为

以下行为是当前系统的重要正确性，不应被新功能破坏：

1. trigger 卡不能提前剧透
2. trigger 卡尽量跟后续稳定手势
3. 结构卡 / 触发卡不能明显重叠
4. 平台画布切换必须影响布局，而不是仅后处理裁切

## 6. 验收清单

实现新功能后，至少要回答这些问题：

1. 不改任何参数时，结果是否比旧版明显更好看
2. 换不同风格时，差异是否足够明显
3. 普通用户是否能不看技术参数就完成主流程
4. 新模板 / 新动效是否没有破坏现有自动时机逻辑
5. 抖音 / 视频号 / YouTube 的布局是否都合理

## 7. 推荐下一步

如果由新的 AI 接手，建议下一轮只做一件大事：

> 先把模板系统和风格联动层做出来。

原因：

- 这是当前最能提升产品感的部分
- 风险低于继续大改底层识别链路
- 对用户感知价值最高
