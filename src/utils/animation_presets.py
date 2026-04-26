"""
动效 preset 注册表

负责从 assets/animations/presets/*.yaml 加载动效定义，
供模板层、结构卡/触发卡默认行为与后续风格联动复用。
"""
from __future__ import annotations

from pathlib import Path

import yaml


ANIMATION_PRESET_DIR = (
    Path(__file__).resolve().parents[2] / "assets" / "animations" / "presets"
)


def load_animation_presets() -> dict[str, dict]:
    presets: dict[str, dict] = {}
    if not ANIMATION_PRESET_DIR.exists():
        return presets

    for path in sorted(ANIMATION_PRESET_DIR.glob("*.y*ml")):
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        name = (data.get("name") or path.stem).strip()
        if not name:
            continue
        presets[name] = data
    return presets
