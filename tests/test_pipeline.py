"""
测试脚本：生成一段合成测试视频，验证字幕 + 信息卡完整流程。
不需要真实视频，完全本地生成。
运行：python tests/test_pipeline.py
"""
import sys
import numpy as np
import cv2
from pathlib import Path

# 项目根路径
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.utils.config_loader import load_config
from src.subtitle.subtitle_renderer import SubtitleRenderer
from src.infocard.card_renderer import InfoCardRenderer
from src.infocard.card_data import InfoCard, TitleCard
from src.face_detect.face_tracker import FaceTracker


def make_test_frame(w: int, h: int, t: float) -> np.ndarray:
    """生成一帧测试画面（渐变背景 + 时间文字）"""
    frame = np.zeros((h, w, 3), dtype=np.uint8)
    # 深蓝渐变背景
    for y in range(h):
        ratio = y / h
        r = int(10 + 30 * ratio)
        g = int(15 + 40 * ratio)
        b = int(40 + 80 * ratio)
        frame[y, :] = [b, g, r]

    # 模拟人脸：左侧画一个圆（让检测器能检测到）
    cx = int(w * 0.25)
    cy = h // 2
    cv2.circle(frame, (cx, cy), 80, (200, 180, 160), -1)  # 脸
    cv2.circle(frame, (cx - 25, cy - 20), 10, (60, 60, 60), -1)  # 左眼
    cv2.circle(frame, (cx + 25, cy - 20), 10, (60, 60, 60), -1)  # 右眼
    cv2.ellipse(frame, (cx, cy + 25), (30, 15), 0, 0, 180, (100, 60, 60), 2)  # 嘴

    # 时间戳文字
    cv2.putText(
        frame, f"t={t:.2f}s", (w - 180, 30),
        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (200, 200, 200), 1
    )
    return frame


def run_test():
    print("=" * 50)
    print("测试：AI 视频剪辑工具基础流程")
    print("=" * 50)

    config = load_config()
    W, H, FPS = 1080, 608, 30
    DURATION = 20  # 秒
    TOTAL_FRAMES = DURATION * FPS

    output_dir = ROOT / "output"
    output_dir.mkdir(exist_ok=True)
    output_path = str(output_dir / "test_output.mp4")

    # 测试字幕（模拟 Whisper 输出）
    subtitle_segments = [
        {"start": 0.0,  "end": 4.5,  "text": "我们现在看看 GPT 到底是怎么成为一个剪辑师的；"},
        {"start": 4.5,  "end": 9.0,  "text": "都是用 GPT 一层一层给我们做出来的。"},
        {"start": 9.0,  "end": 13.0, "text": "嗯，准备好你的GPT，"},
        {"start": 13.0, "end": 17.0, "text": "从自然语言到完整时间线，方法非常清晰。"},
        {"start": 17.0, "end": 20.0, "text": "接下来我们进入实际演示环节。"},
    ]

    # 测试信息卡
    cards = [
        TitleCard(
            big_title="看看 GPT\n怎么成为\n剪辑师",
            highlight_words=["剪辑师"],
            label="Tutorial starts here",
            description="从自然语言到完整时间线，下一段直接进入方法。",
            start_time=0.0,
            end_time=4.5,
            side="left",
        ),
        InfoCard(title="第一层：字幕节奏", subtitle="精准贴合讲述内容",
                 start_time=4.5, end_time=9.0, side=None),
        InfoCard(title="第二层：重点标题", subtitle="只服务关键理解点",
                 start_time=4.5, end_time=9.0, side=None),
        InfoCard(title="第三层：画面调度", subtitle="人物与信息形成平衡",
                 start_time=4.5, end_time=9.0, side=None),
        InfoCard(title="准备好你的 GPT", subtitle="从这一刻开始，进入真正的操作演示。",
                 label="NEXT", highlight_words=["GPT"],
                 start_time=9.0, end_time=13.0, side="left"),
    ]

    # 初始化渲染器
    subtitle_renderer = SubtitleRenderer(config, W, H)
    card_renderer = InfoCardRenderer(config, W, H)
    face_tracker = FaceTracker(config)

    # 初始化写出器
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(output_path, fourcc, FPS, (W, H))

    print(f"[Test] 生成 {TOTAL_FRAMES} 帧...")
    highlight_kw = ["GPT", "剪辑师"]

    for frame_idx in range(TOTAL_FRAMES):
        t = frame_idx / FPS
        frame = make_test_frame(W, H, t)

        # 人脸检测（每5帧）
        face_side = "left"  # 测试图像人脸在左，信息卡应在右
        if frame_idx % 5 == 0:
            face_side = face_tracker.process_frame(frame)

        # 字幕叠加
        seg = subtitle_renderer.get_active_subtitle(subtitle_segments, t)
        if seg:
            frame = subtitle_renderer.render_frame(
                frame,
                seg["text"],
                extra_keywords=highlight_kw,
                words=seg.get("words"),
                current_time=t,
            )

        # 信息卡叠加
        active = [c for c in cards if c.start_time <= t <= c.end_time]
        if active:
            info_cards = [c for c in active if isinstance(c, InfoCard)]
            title_cards = [c for c in active if isinstance(c, TitleCard)]
            for tc in title_cards:
                frame = card_renderer.render_frame(frame, [tc], face_side)
            if info_cards:
                frame = card_renderer.render_frame_multi(frame, info_cards, face_side)

        writer.write(frame)

        if frame_idx % (FPS * 5) == 0:
            print(f"  进度: {t:.0f}s / {DURATION}s")

    writer.release()
    face_tracker.close()

    file_size = Path(output_path).stat().st_size / 1024 / 1024
    print(f"\n[Test] ✅ 测试完成！")
    print(f"  输出文件: {output_path}")
    print(f"  文件大小: {file_size:.1f} MB")
    print(f"  分辨率:   {W}x{H} @ {FPS}fps")
    print(f"  时长:     {DURATION}s")


if __name__ == "__main__":
    run_test()
