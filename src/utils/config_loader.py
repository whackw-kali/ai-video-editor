"""配置加载工具"""
import yaml
import os
from pathlib import Path


def load_config(config_path: str = None) -> dict:
    """加载 YAML 配置文件，合并默认配置"""
    default_path = Path(__file__).parent.parent.parent / "config" / "default.yaml"
    with open(default_path, "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    if config_path and os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            user_config = yaml.safe_load(f) or {}
        config = deep_merge(config, user_config)

    return config


def deep_merge(base: dict, override: dict) -> dict:
    """递归合并两个字典，override 优先"""
    result = base.copy()
    for k, v in override.items():
        if k in result and isinstance(result[k], dict) and isinstance(v, dict):
            result[k] = deep_merge(result[k], v)
        else:
            result[k] = v
    return result
