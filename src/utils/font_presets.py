"""
字体 preset 注册表

负责从 assets/fonts/presets/*.yaml 加载整套字体方案，
供卡片模板、标题卡与后续整片风格联动复用。
"""
from __future__ import annotations

from pathlib import Path

import yaml


FONT_PRESET_DIR = (
    Path(__file__).resolve().parents[2] / "assets" / "fonts" / "presets"
)


def load_font_presets() -> dict[str, dict]:
    presets: dict[str, dict] = {}
    if not FONT_PRESET_DIR.exists():
        return presets

    for path in sorted(FONT_PRESET_DIR.glob("*.y*ml")):
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        name = (data.get("name") or path.stem).strip()
        if not name:
            continue
        presets[name] = data
    return presets
