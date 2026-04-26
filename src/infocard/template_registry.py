"""
信息卡模板注册表

负责从 assets/templates/cards/*.yaml 加载模板定义。
模板目前只覆盖“视觉层”参数，保持现有 style/theme 语义不变。
"""
from __future__ import annotations

from pathlib import Path

import yaml


CARD_TEMPLATE_DIR = (
    Path(__file__).resolve().parents[2] / "assets" / "templates" / "cards"
)


def load_card_templates() -> dict[str, dict]:
    templates: dict[str, dict] = {}
    if not CARD_TEMPLATE_DIR.exists():
        return templates

    for path in sorted(CARD_TEMPLATE_DIR.glob("*.y*ml")):
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        name = (data.get("name") or path.stem).strip()
        if not name:
            continue
        templates[name] = data
    return templates
