import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.utils.video_preprocessor import (
    _normalize_text,
    _merge_ranges,
    _subtract_ranges,
    _detect_repeat_cuts,
)


def run_test():
    assert _normalize_text("  这个 张一鸣 就是 啊  ") == "张一鸣"
    assert _normalize_text("DeepSeek，发布！") == "deepseek发布"

    merged = _merge_ranges([(0, 500), (620, 900), (1400, 1800)], max_gap_ms=150, total_ms=2000)
    assert merged == [(0, 900), (1400, 1800)]

    kept = _subtract_ranges([(0, 2000)], [(200, 400), (900, 1200)])
    assert kept == [(0, 200), (400, 900), (1200, 2000)]

    subtitle_segments = [
        {"start": 10.0, "end": 10.8, "text": "我们先看张一鸣"},
        {"start": 11.0, "end": 12.2, "text": "我们先看张一鸣的观点"},
        {"start": 15.0, "end": 15.5, "text": "再看乔布斯"},
    ]
    cuts = _detect_repeat_cuts(subtitle_segments, mode="natural", total_ms=30000)
    assert len(cuts) == 1
    cut_start, cut_end = cuts[0]
    assert cut_start <= 10000
    assert cut_end >= 10800

    print("✅ 视频预处理规划测试通过")


if __name__ == "__main__":
    run_test()
