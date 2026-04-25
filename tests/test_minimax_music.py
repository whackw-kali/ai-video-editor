"""
MiniMax 配乐生成测试
生成一段适合生日视频的背景音乐，保存到 output/
"""
import sys
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

MINIMAX_API_KEY = "sk-cp-J6FB71SwJTZNnlCAcXt9zLu3rsDbEQ_bBZXKJclqT0Wbxvc6Gcq_e3V5Nkp8nJnAzO6ifH_k3h-qY9gml99Yzbay6wZouuyGGh3IJAVr1KPGSopIBoedD-w"

# 模拟生日视频的字幕
TEST_SUBTITLES = [
    {"start": 0.0,  "end": 3.5,  "text": "大家好，今天是我的生日！"},
    {"start": 3.5,  "end": 7.0,  "text": "非常开心和大家分享这个特别的时刻"},
    {"start": 7.0,  "end": 11.0, "text": "感谢每一位朋友的祝福与陪伴"},
    {"start": 11.0, "end": 15.0, "text": "希望新的一年继续努力，继续成长"},
    {"start": 15.0, "end": 18.5, "text": "也祝大家都能实现自己的梦想！"},
]

OUTPUT_MUSIC = str(ROOT / "output" / "birthday_bgm.mp3")


def test_music_generation():
    from src.ai_generator.music_generator import MusicGenerator

    print("=" * 50)
    print("MiniMax Music 2.6 配乐生成测试")
    print("=" * 50)

    gen = MusicGenerator(api_key=MINIMAX_API_KEY)

    # 生成纯音乐背景
    print("\n▶ 生成生日主题背景音乐（纯音乐）...")
    music_path = gen.generate_for_video(
        subtitle_segments=TEST_SUBTITLES,
        video_duration=21.6,
        output_music_path=OUTPUT_MUSIC,
        is_instrumental=True,
    )

    size_kb = Path(music_path).stat().st_size / 1024
    print(f"\n✅ 音乐生成成功！")
    print(f"   文件: {music_path}")
    print(f"   大小: {size_kb:.0f} KB")

    return music_path


if __name__ == "__main__":
    test_music_generation()
