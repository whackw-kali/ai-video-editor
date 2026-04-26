"""
AI 自动信息卡生成器
把字幕文本发给大模型（GPT / DeepSeek / Qwen），自动返回结构化 YAML 信息卡配置。

支持三种接口：
  - provider: "openai"   → OpenAI GPT-4o / GPT-4o-mini
  - provider: "deepseek" → DeepSeek Chat（兼容 OpenAI SDK）
  - provider: "qwen"     → 阿里云 Qwen-Long / Qwen-Plus（兼容 OpenAI SDK）

用法：
    gen = AICardGenerator(provider="deepseek", api_key="sk-xxx")
    yaml_text = gen.generate(subtitle_segments)
    cards, keywords = gen.parse_to_cards(yaml_text)
"""
import json
import re
import yaml
from typing import Optional
from pathlib import Path


# ── Prompt 模板 ─────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """你是一位专业的视频剪辑助手。
你的任务是：根据提供的视频字幕，自动生成视频信息卡配置。

输出要求：
1. 严格输出 YAML 格式，不要输出任何解释文字
2. 从字幕中识别 3~6 个关键节点，每个节点生成一张信息卡
3. 第一张卡片用 type: title（大标题卡），其余用 type: info（小信息卡）
4. highlight_words 只填 1~2 个最关键的词
5. side 统一填 auto（由人脸检测决定位置）
6. fade_in 和 fade_out 控制动画时长（秒），建议 0.3~0.6
7. 信息卡的时间区间要自然分布，不要全部堆在一起
8. info 卡的 title 填写实际内容的概括，禁止使用"要点"/"第一层"/"第二步"等结构性词汇
9. info 卡不要设置 label 字段（序号由系统自动添加 ①②③）

输出格式示例：
```yaml
highlight_keywords:
  - 关键词1
  - 关键词2

cards:
  - type: title
    big_title: "主标题\\n一句话概括"
    highlight_words: [高亮词]
    description: 视频一句话简介
    start_time: 0
    end_time: 8
    side: left
    fade_in: 0.5
    fade_out: 0.3

  - type: info
    title: "实际内容标题（10字内）"
    subtitle: 简短描述
    start_time: 8
    end_time: 18
    side: auto
    fade_in: 0.4
    fade_out: 0.3
```

注意：只输出 YAML 代码块，不要输出任何其他内容。"""


# 全自动生成专用 Prompt（两层信息卡统筹设计）
AUTO_SYSTEM_PROMPT = """你是一位专业的视频内容分析师和信息卡设计师。
你需要为视频设计「两层信息卡系统」，让叠加的卡片与视频讲述内容高度契合、实时呼应。

════════════════════════════════════
第一层：结构卡（layer: structure）
════════════════════════════════════
目的：概括当前段落主题，帮助观众理解"这段在讲什么"
• 数量：3~5张，覆盖视频关键段落（开场/核心观点/步骤/总结）
• 显示时长：从本段开始持续到下一张结构卡出现
  end_time = 下一张结构卡的 start_time（最后一张 = 视频总时长）
• 样式：list（多要点并列）或 highlight（单一结论/重点）
• 内容：段落主题的精炼概括，只写结论和大框架，不涉及具体数字/人名细节
• 动画：slide（从侧边滑入，稳重感）

════════════════════════════════════
第二层：触发卡（layer: trigger）
════════════════════════════════════
目的：当视频中提到或指向具体实体时，即时弹出补充说明，让观众瞬间了解背景
• 触发条件：
  - 字幕里出现重要实体——人名、公司名、专业概念、具体数字/百分比、产品名、书名、地名
  - 或者说话里有明显指向语：如“这里”“这里看”“右边”“左边”“上边”“下边”“头顶”“这个”“这本书”“这个公司”
• 数量：3~8张（依内容密度，不要强行凑数，没有合适触发点就不生成）
• 显示时长：短暂弹出后消失 end_time = start_time + 6
• start_time：字幕中该关键词首次出现的精确时间戳
• trigger_keyword：填写触发该卡的具体词（如"张一鸣"、"字节跳动"、"日活3亿"）
• 样式根据实体类型选择：
  - 人物/人名     → highlight（人物简介：姓名/身份/代表成就）
  - 公司/组织     → highlight（机构简介：定位/规模/代表产品）
  - 数据/百分比   → stats（大数字居中 + 指标说明）
  - 操作步骤      → steps（分步说明）
  - 金句/核心观点 → quote（大字引用 + 来源）
  - 概念/术语     → highlight（定义卡：一句话说清楚是什么）
• 动画：pop（从下方弹出，吸引注意）

════════════════════════════════════
协调规则（必须严格遵守）
════════════════════════════════════
1. 触发卡的内容必须是结构卡没有覆盖的「新信息」，不重复结构卡已经说过的内容
2. 数字和事实绝对不能矛盾：两层卡片提到同一指标时数值必须一致
3. 如果结构卡已经清晰覆盖了某实体，不再为该实体生成触发卡
4. 同一段落内，两层卡片的 theme 保持相同或相近，视觉风格统一
5. 触发卡是对结构卡的「纵深补充」：结构卡讲"面"，触发卡讲"点"，合在一起给完整图景
6. 对于人物/公司触发卡，不能只写“他是谁/它是什么”的百科简介；必须优先补充“这次视频里提到他的哪一点”
7. 如果视频此刻在讲人物的名言、性格、做法、观点、争议、习惯、代表说法，items 第一条必须直接反映这个当前语境
8. 人物卡禁止输出问句残片，如“哪些话”“是什么”“怎么样”；必须直接输出答案或结论短语
9. 人物卡推荐结构：
   - subtitle: 他是谁（身份/职位）
   - items[0]: 本次视频里正在讲的那一点（名言/理念/性格/做法）
   - items[1:]: 额外背景或代表成就
10. 触发卡的 start_time 优先贴近“首次明确提到实体”的时间，不要因为后面的解释句把卡片拖晚好几秒

════════════════════════════════════
主题选择规则
════════════════════════════════════
- tech: 技术、编程、AI、工具、产品
- tutorial: 教程、步骤、方法、操作指南
- inspirational: 励志、故事、成长、目标、挑战
- emotional: 情感、回忆、感悟、心理
- celebration: 生日、庆祝、节日、成就
- business: 商业、管理、效率、职场
- default: 其他通用内容

════════════════════════════════════
标题写法规范
════════════════════════════════════
- title 必须是实际内容，例如："张一鸣"、"字节跳动估值"、"三步快速入门"
- 严禁使用结构性词汇：不能用"要点"、"第一点"、"第二层"、"步骤一"等
- info 卡不要设置 label 字段（序号由系统自动渲染 ①②③）

════════════════════════════════════
card_template_hint（可选字段，提升视觉匹配度）
════════════════════════════════════
每张 info 卡可以携带 card_template_hint 字段，系统会优先使用该模板渲染。
可选值（根据卡片内容语义选最合适的一个）：
- person_card      → 人物介绍卡（有姓名/职位/成就）
- compare_card     → 对比卡（A vs B、优劣对比）
- stats_bold       → 数据大字卡（核心数字突出展示）
- quote_editorial  → 引用卡（普通）
- quote_emotional  → 引用卡（情绪/金句，更柔和圆角）
- steps_minimal    → 步骤卡（操作流程/分步说明）
- knowledge_board  → 知识板卡（教学/科普/章节小结）
- knowledge_light  → 知识浅色卡（结构卡，轻量教学）
- business_dark    → 商业深色卡（通用商业内容）
- business_gold    → 商业金色卡（商业亮点/触发卡）
- tech_glass       → 科技玻璃卡（科技类触发卡）
- tech_clean       → 科技简洁卡（科技类结构卡）
不确定时省略此字段即可，系统会自动匹配。

════════════════════════════════════
输出格式（严格 YAML，不输出任何解释）
════════════════════════════════════

```yaml
highlight_keywords:
  - 关键词1
  - 关键词2

cards:
  # ── 片头大标题卡 ──
  - type: title
    big_title: "视频主题\\n一句话概括"
    highlight_words: [高亮词]
    description: 视频一句话简介
    start_time: 0
    end_time: <第一张结构卡 start_time>
    side: left
    theme: <主题>
    animation: fade
    fade_in: 0.5
    fade_out: 0.3

  # ── 结构卡（segment 1）──
  - type: info
    layer: structure
    title: "段落主题概括（10字内）"
    style: list
    card_template_hint: tech_clean   # 可选，省略则自动匹配
    animation: slide
    items:
      - 要点一（15字内）
      - 要点二（15字内）
    start_time: 8
    end_time: 30          # = 下一张结构卡 start_time
    side: auto
    theme: tech
    fade_in: 0.4
    fade_out: 0.3

  # ── 触发卡（在 segment 1 内提到"张一鸣"时）──
  - type: info
    layer: trigger
    trigger_keyword: "张一鸣"
    title: "张一鸣"
    subtitle: "字节跳动创始人"
    style: highlight
    card_template_hint: person_card  # 人物卡模板
    animation: pop
    items:
      - 延迟满足
      - 抖音 / TikTok 创始人
      - 长期关注信息分发
    highlight_words: ["字节跳动"]
    start_time: 15.2      # 字幕中首次提到"张一鸣"的时间
    end_time: 21.2        # start_time + 6
    side: auto
    theme: tech
    fade_in: 0.3
    fade_out: 0.3

  # ── 触发卡（提到具体数据时）──
  - type: info
    layer: trigger
    trigger_keyword: "日活3亿"
    title: "抖音日活用户"
    style: stats
    card_template_hint: stats_bold   # 数据大字卡
    animation: pop
    items:
      - "3亿+"
      - 2023年数据，同比增长 40%
    start_time: 22.5
    end_time: 28.5
    side: auto
    theme: tech
    fade_in: 0.3
    fade_out: 0.3
```

重要规则：
- 结构卡 end_time = 下一张结构卡 start_time（最后一张结构卡 = 视频总时长）
- 触发卡 end_time = start_time + 6（固定短暂显示后消失）
- 触发卡 start_time = 字幕中该关键词的精确时间戳（不要估算，要对应字幕）
- 两层卡片信息互补不重叠，不矛盾
- 只输出 YAML 代码块"""

USER_PROMPT_TEMPLATE = """以下是视频字幕（带时间轴），视频总时长约 {duration:.0f} 秒：

{subtitle_text}

请根据以上内容，生成适合这个视频的信息卡配置 YAML。"""


class AICardGenerator:
    """AI 自动信息卡生成器，支持 OpenAI / DeepSeek / Qwen"""

    # 各 provider 的 API 端点和默认模型
    PROVIDERS = {
        "openai": {
            "base_url": "https://api.openai.com/v1",
            "model":    "gpt-4o-mini",
        },
        "deepseek": {
            "base_url": "https://api.deepseek.com/v1",
            "model":    "deepseek-chat",
        },
        "qwen": {
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "model":    "qwen-plus",
        },
    }

    def __init__(
        self,
        provider: str = "deepseek",
        api_key: str = None,
        model: str = None,
        temperature: float = 0.3,
    ):
        if provider not in self.PROVIDERS:
            raise ValueError(f"不支持的 provider: {provider}，可选: {list(self.PROVIDERS)}")

        self.provider    = provider
        self.api_key     = api_key or self._read_key_from_env(provider)
        self.base_url    = self.PROVIDERS[provider]["base_url"]
        self.model       = model or self.PROVIDERS[provider]["model"]
        self.temperature = temperature
        self._client     = None

    def _read_key_from_env(self, provider: str) -> Optional[str]:
        import os
        env_map = {
            "openai":   "OPENAI_API_KEY",
            "deepseek": "DEEPSEEK_API_KEY",
            "qwen":     "DASHSCOPE_API_KEY",
        }
        return os.environ.get(env_map.get(provider, ""), None)

    def _get_client(self):
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError:
                raise ImportError("请安装 openai SDK: pip install openai")
            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url)
        return self._client

    def generate(
        self,
        subtitle_segments: list[dict],
        extra_instruction: str = "",
    ) -> str:
        """
        把字幕发给大模型，返回 YAML 字符串。

        Args:
            subtitle_segments: Whisper 输出的字幕段列表
            extra_instruction: 额外补充指令（如"重点突出技术方法"）

        Returns:
            YAML 文本字符串
        """
        if not subtitle_segments:
            raise ValueError("字幕为空，无法生成信息卡")

        if not self.api_key:
            raise ValueError(f"未设置 {self.provider} API Key，请传入 api_key 参数或设置环境变量")

        # 构建字幕文本
        subtitle_text = self._format_subtitles(subtitle_segments)
        duration = subtitle_segments[-1]["end"]

        user_content = USER_PROMPT_TEMPLATE.format(
            duration=duration,
            subtitle_text=subtitle_text,
        )
        if extra_instruction:
            user_content += f"\n\n额外要求：{extra_instruction}"

        print(f"[AICardGenerator] 调用 {self.provider} ({self.model})...")
        client = self._get_client()
        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": user_content},
            ],
            temperature=self.temperature,
            max_tokens=2000,
        )
        raw = response.choices[0].message.content
        print(f"[AICardGenerator] 生成完成，tokens: {response.usage.total_tokens}")
        return self._extract_yaml(raw)

    def parse_to_cards(
        self,
        yaml_text: str,
        subtitle_segments: list[dict] = None,
    ):
        """
        把 YAML 文本解析为 (cards, keywords) 元组。
        直接复用 card_config_loader 的逻辑。
        AI 输出的 card_template_hint 会被提升为 template 字段（优先级高于自动匹配）。
        """
        from src.infocard.card_config_loader import load_cards_from_json_str
        from src.ai_generator.trigger_time_aligner import align_trigger_cards, enrich_trigger_cards_with_context
        # 先转成 JSON 再走统一接口
        data = yaml.safe_load(yaml_text)

        # 把 card_template_hint 提升为 template（AI 明确指定时直接使用，不再自动匹配覆盖）
        for item in (data or {}).get("cards", []):
            if isinstance(item, dict):
                hint = (item.get("card_template_hint") or "").strip()
                if hint and not item.get("template"):
                    item["template"] = hint

        json_str = json.dumps(data, ensure_ascii=False)
        cards, keywords = load_cards_from_json_str(json_str)
        if subtitle_segments:
            align_trigger_cards(cards, subtitle_segments)
            enrich_trigger_cards_with_context(cards, subtitle_segments)
        return cards, keywords

    def generate_and_parse(
        self,
        subtitle_segments: list[dict],
        extra_instruction: str = "",
        save_yaml_to: str = None,
    ):
        """
        一步完成：生成 YAML + 解析为 cards。
        可选保存 YAML 文件（save_yaml_to 填路径）。
        """
        yaml_text = self.generate(subtitle_segments, extra_instruction)

        if save_yaml_to:
            Path(save_yaml_to).write_text(yaml_text, encoding="utf-8")
            print(f"[AICardGenerator] YAML 已保存: {save_yaml_to}")

        cards, keywords = self.parse_to_cards(
            yaml_text,
            subtitle_segments=subtitle_segments,
        )
        return cards, keywords, yaml_text

    @staticmethod
    def _format_subtitles(segments: list[dict]) -> str:
        """把字幕段格式化为易于 LLM 理解的文本"""
        lines = []
        for s in segments:
            start = f"{s['start']:.1f}"
            end   = f"{s['end']:.1f}"
            lines.append(f"[{start}s - {end}s] {s['text']}")
        return "\n".join(lines)

    @staticmethod
    def _extract_yaml(text: str) -> str:
        """从 LLM 输出中提取 YAML 代码块"""
        # 匹配 ```yaml ... ``` 或直接的 YAML 内容
        m = re.search(r"```(?:yaml)?\n(.*?)```", text, re.DOTALL)
        if m:
            return m.group(1).strip()
        # 直接返回（假设是纯 YAML）
        return text.strip()


    def auto_generate_all(
        self,
        subtitle_segments: list[dict],
        video_duration: float = None,
        save_yaml_to: str = None,
        extra_instruction: str = "",
    ):
        """
        全自动模式：AI 分析全文 → 生成包含时间/内容/风格的完整卡片配置。
        无需用户提供任何大纲，上传视频即可自动完成。

        Returns:
            (cards, keywords, yaml_text)
        """
        if not subtitle_segments:
            raise ValueError("字幕为空，无法自动生成信息卡")

        subtitle_text = self._format_subtitles(subtitle_segments)
        duration = video_duration or subtitle_segments[-1]["end"]

        user_content = (
            f"视频总时长：{duration:.0f} 秒\n\n"
            f"字幕内容（带时间戳）：\n{subtitle_text}\n\n"
            f"请全自动分析并生成信息卡配置。info 卡的 end_time 统一设为 {duration:.0f}（视频结束）。"
        )
        if extra_instruction:
            user_content += f"\n\n额外要求：{extra_instruction}"

        print(f"[AICardGenerator] 全自动生成模式，分析 {len(subtitle_segments)} 段字幕...")
        client = self._get_client()
        response = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": AUTO_SYSTEM_PROMPT},
                {"role": "user",   "content": user_content},
            ],
            temperature=0.2,
            max_tokens=3000,
        )
        raw = response.choices[0].message.content
        print(f"[AICardGenerator] 全自动生成完成，tokens: {response.usage.total_tokens}")

        yaml_text = self._extract_yaml(raw)

        if save_yaml_to:
            Path(save_yaml_to).write_text(yaml_text, encoding="utf-8")
            print(f"[AICardGenerator] YAML 已保存: {save_yaml_to}")

        cards, keywords = self.parse_to_cards(
            yaml_text,
            subtitle_segments=subtitle_segments,
        )
        print(f"[AICardGenerator] 共生成 {len(cards)} 张信息卡")
        return cards, keywords, yaml_text


# ── 快捷函数 ─────────────────────────────────────────────────────────────────

def auto_generate_cards(
    subtitle_segments: list[dict],
    provider: str = "deepseek",
    api_key: str = None,
    model: str = None,
    extra_instruction: str = "",
    save_yaml_to: str = None,
):
    """
    一行代码调用 AI 生成信息卡配置。

    示例：
        cards, kw, yaml_txt = auto_generate_cards(segs, provider="deepseek", api_key="sk-xxx")
    """
    gen = AICardGenerator(provider=provider, api_key=api_key, model=model)
    return gen.generate_and_parse(subtitle_segments, extra_instruction, save_yaml_to)
