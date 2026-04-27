import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.subtitle.whisper_transcriber import _merge_short_segments, _get_cache_path, load_known_terms, correct_subtitles_with_terms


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

    terms = load_known_terms(str(ROOT / "assets" / "dictionaries" / "known_terms.yaml"))
    assert "张一鸣" in terms
    assert "DeepSeek" in terms

    corrected = correct_subtitles_with_terms(
        [{
            "start": 0.0,
            "end": 1.0,
            "text": "Deep Seak 发布新模型",
            "words": [
                {"word": "Deep", "start": 0.0, "end": 0.2},
                {"word": "Seak", "start": 0.2, "end": 0.4},
                {"word": "发布", "start": 0.4, "end": 0.6},
                {"word": "新模型", "start": 0.6, "end": 1.0},
            ],
        }],
        terms,
    )
    assert corrected[0]["text"].startswith("DeepSeek")

    repaired = correct_subtitles_with_terms(
        [{
            "start": 2.0,
            "end": 2.8,
            "text": "他的歌颜就在这里",
            "words": [
                {"word": "他", "start": 2.0, "end": 2.1},
                {"word": "的", "start": 2.1, "end": 2.15},
                {"word": "歌颜", "start": 2.15, "end": 2.4},
                {"word": "就在这里", "start": 2.4, "end": 2.8},
            ],
        }],
        [],
    )
    assert repaired[0]["text"] == "他的格言就在这里"

    print("✅ Whisper 后处理测试通过")


if __name__ == "__main__":
    run_test()
