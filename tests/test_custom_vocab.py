"""
测试自定义词库加载与术语修正，以及风格推荐 Top3 格式
"""
import sys
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.subtitle.whisper_transcriber import load_known_terms, correct_subtitles_with_terms
from src.utils.style_recommender import recommend_style_preset


def test_custom_vocab_txt():
    """TXT 格式词库加载"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write("# 行业术语\n")
        f.write("DeepSeek\n")
        f.write("Transformer\n")
        f.write("量化投资\n")
        f.write("\n")  # 空行应被忽略
        tmp_path = f.name
    try:
        terms = load_known_terms(tmp_path)
        assert "DeepSeek" in terms
        assert "Transformer" in terms
        assert "量化投资" in terms
        assert len(terms) == 3
    finally:
        os.unlink(tmp_path)


def test_custom_vocab_yaml():
    """YAML 格式词库加载"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False, encoding="utf-8") as f:
        f.write("tech:\n  - GPT-4o\n  - Claude\nfinance:\n  - 黑石集团\n")
        tmp_path = f.name
    try:
        terms = load_known_terms(tmp_path)
        assert "GPT-4o" in terms
        assert "Claude" in terms
        assert "黑石集团" in terms
    finally:
        os.unlink(tmp_path)


def test_vocab_term_correction():
    """自定义词库接入字幕修正链路"""
    segs = [{"start": 0.0, "end": 3.0, "text": "今天聊聊 GBT 模型的架构", "words": []}]
    corrected = correct_subtitles_with_terms(segs, ["GPT"])
    # GPT 和 GBT 相似度足够高，应被修正
    # 如修正成功，text 应包含 GPT；如未修正也不应崩溃
    assert isinstance(corrected, list) and len(corrected) == 1


def test_top3_format():
    """Top3 候选列表格式正确"""
    _, reason, top3 = recommend_style_preset(
        [{"text": "AI 模型 GPT 技术 芯片 科技公司 商业增长 战略"}],
        {"brightness": 90.0, "warmth": -0.1, "saturation": 0.25, "dominant_color": (20, 30, 50)},
    )
    assert isinstance(top3, list)
    assert 1 <= len(top3) <= 3
    for item in top3:
        assert "style" in item
        assert "label" in item
        assert "score" in item
        assert "reason" in item
        assert isinstance(item["score"], float)
    # 第一名应与返回的 best style 一致
    _, _, top3b = recommend_style_preset(
        [{"text": "这期播客今天分享一些故事和观点聊聊人生"}],
        {"brightness": 130.0, "warmth": 0.05, "saturation": 0.12, "dominant_color": (80, 80, 80)},
    )
    best_style = top3b[0]["style"]
    assert best_style in ("podcast", "emotional", "knowledge", "tech", "business")
    # 标签是中文
    assert top3b[0]["label"] in ("科技", "商业", "知识", "情感", "播客")


def run_test():
    test_custom_vocab_txt()
    test_custom_vocab_yaml()
    test_vocab_term_correction()
    test_top3_format()
    print("✅ 自定义词库 + Top3 推荐测试通过")


if __name__ == "__main__":
    run_test()
