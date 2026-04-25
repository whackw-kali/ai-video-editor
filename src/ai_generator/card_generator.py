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

输出格式示例：
```yaml
highlight_keywords:
  - 关键词1
  - 关键词2

cards:
  - type: title
    big_title: "主标题\\n副标题"
    highlight_words: [副标题]
    label: "INTRO"
    description: 描述文字
    start_time: 0
    end_time: 8
    side: left
    fade_in: 0.5
    fade_out: 0.3

  - type: info
    title: "要点一：标题"
    subtitle: 简短描述
    start_time: 8
    end_time: 18
    side: auto
    fade_in: 0.4
    fade_out: 0.3
```

注意：只输出 YAML 代码块，不要输出任何其他内容。"""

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

    def parse_to_cards(self, yaml_text: str):
        """
        把 YAML 文本解析为 (cards, keywords) 元组。
        直接复用 card_config_loader 的逻辑。
        """
        from src.infocard.card_config_loader import load_cards_from_json_str
        # 先转成 JSON 再走统一接口
        data = yaml.safe_load(yaml_text)
        json_str = json.dumps(data, ensure_ascii=False)
        return load_cards_from_json_str(json_str)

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

        cards, keywords = self.parse_to_cards(yaml_text)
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
