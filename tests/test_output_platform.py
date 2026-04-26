import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.video_processor import VideoProcessor


def run_test():
    assert VideoProcessor._resolve_canvas_size(1280, 720, "youtube") == (1280, 720)
    assert VideoProcessor._resolve_canvas_size(1280, 720, "douyin") == (720, 1280)
    assert VideoProcessor._resolve_canvas_size(1280, 720, "wechat") == (720, 840)
    assert VideoProcessor._resolve_canvas_size(1280, 720, "instagram") == (720, 720)

    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    douyin = VideoProcessor._compose_platform_canvas(frame, "douyin", 720, 1280)
    wechat = VideoProcessor._compose_platform_canvas(frame, "wechat", 720, 840)
    instagram = VideoProcessor._compose_platform_canvas(frame, "instagram", 720, 720)

    assert douyin.shape[:2] == (1280, 720)
    assert wechat.shape[:2] == (840, 720)
    assert instagram.shape[:2] == (720, 720)

    print("✅ 输出平台画布测试通过")


if __name__ == "__main__":
    run_test()
