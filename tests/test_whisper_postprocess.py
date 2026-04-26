import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.subtitle.whisper_transcriber import _merge_short_segments, _get_cache_path


def run_test():
    segments = [
        {
            "start": 0.0,
            "end": 0.22,
            "text": "毛泽东",
            "words": [{"word": "毛泽东", "start": 0.0, "end": 0.22}],
        },
        {
            "start": 0.28,
            "end": 0.62,
            "text": "在这里",
            "words": [{"word": "在这里", "start": 0.28, "end": 0.62}],
        },
        {
            "start": 1.10,
            "end": 2.10,
            "text": "我们继续往下看",
            "words": [{"word": "我们继续往下看", "start": 1.10, "end": 2.10}],
        },
    ]

    merged = _merge_short_segments(segments, min_segment_duration=0.6, max_merge_gap=0.18)
    assert len(merged) == 2
    assert merged[0]["text"] == "毛泽东在这里"
    assert merged[0]["start"] == 0.0
    assert merged[0]["end"] == 0.62
    assert len(merged[0]["words"]) == 2

    cache_path = _get_cache_path(
        "/tmp/demo.mp4",
        "base",
        "zh",
        "/tmp/cache",
        word_timestamps=True,
        merge_short_segments=True,
        min_segment_duration=0.6,
        max_merge_gap=0.18,
    )
    assert cache_path.name.endswith("wt1_ms1_600_180.json")

    print("✅ Whisper 后处理测试通过")


if __name__ == "__main__":
    run_test()

