"""
动态信息卡配置加载器
支持 YAML 和 JSON 格式，运行时加载无需改代码。

YAML 示例见 config/cards_example.yaml
"""
import json
import yaml
from pathlib import Path
from typing import Union
from .card_data import InfoCard, TitleCard


def load_cards_from_file(
    path: str,
) -> tuple[list[Union[InfoCard, TitleCard]], list[str]]:
    """
    从 YAML 或 JSON 文件加载信息卡配置。

    Returns:
        (cards, highlight_keywords)
        cards: InfoCard / TitleCard 列表
        highlight_keywords: 字幕全局高亮词列表
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"配置文件不存在: {path}")

    suffix = path.suffix.lower()
    with open(path, "r", encoding="utf-8") as f:
        if suffix in (".yaml", ".yml"):
            data = yaml.safe_load(f)
        elif suffix == ".json":
            data = json.load(f)
        else:
            raise ValueError(f"不支持的格式: {suffix}，请使用 .yaml 或 .json")

    keywords = data.get("highlight_keywords", [])
    cards = []

    for item in data.get("cards", []):
        card_type = item.get("type", "info").lower()

        # 通用字段
        start = float(item.get("start_time", 0.0))
        end   = float(item.get("end_time", float("inf")))
        side  = item.get("side", None)
        if side == "auto":
            side = None

        # 动画参数（存到 metadata 里，AnimationEngine 读取）
        fade_in  = float(item.get("fade_in", 0.3))
        fade_out = float(item.get("fade_out", 0.2))

        if card_type == "title":
            card = TitleCard(
                big_title=item.get("big_title", ""),
                highlight_words=item.get("highlight_words", []),
                label=item.get("label", ""),
                description=item.get("description", ""),
                start_time=start,
                end_time=end,
                side=side or "left",
            )
        else:
            card = InfoCard(
                title=item.get("title", ""),
                subtitle=item.get("subtitle", ""),
                label=item.get("label", ""),
                highlight_words=item.get("highlight_words", []),
                start_time=start,
                end_time=end,
                side=side,
            )

        # 把动画参数附在 card 上（扩展属性）
        card._fade_in  = fade_in
        card._fade_out = fade_out
        cards.append(card)

    print(f"[CardLoader] 从 {path.name} 加载了 {len(cards)} 张信息卡")
    return cards, keywords


def load_cards_from_json_str(json_str: str) -> tuple[list, list[str]]:
    """从 JSON 字符串加载（Gradio UI 传入时使用）"""
    import tempfile, os
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json",
                                     delete=False, encoding="utf-8") as f:
        f.write(json_str)
        tmp = f.name
    result = load_cards_from_file(tmp)
    os.unlink(tmp)
    return result
