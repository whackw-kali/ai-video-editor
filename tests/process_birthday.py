"""
处理生日测试视频：Whisper 转录 + 字幕 + 信息卡 + 人脸检测定位
"""
import sys
import cv2
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.utils.config_loader import load_config
from src.subtitle.whisper_transcriber import transcribe_video, export_srt
from src.subtitle.subtitle_renderer import SubtitleRenderer
from src.infocard.card_renderer import InfoCardRenderer
from src.infocard.card_data import InfoCard, TitleCard
from src.face_detect.face_tracker import FaceTracker

INPUT  = "/sessions/happy-great-dirac/mnt/uploads/e90df1aa-fc67-4a76-951d-c64e87390900-1777047186780_生日测试.mov"
OUTPUT = str(ROOT / "output" / "生日测试_output.mp4")
CACHE  = str(ROOT / "output" / ".subtitle_cache")


def main():
    config = load_config()

    # ---- 1. 语音转录 ----
    print("\n▶ 步骤1：Whisper 语音转录...")
    segs = transcribe_video(INPUT, model_size="base", language="zh", cache_dir=CACHE)
    print(f"  共 {len(segs)} 段字幕：")
    for s in segs:
        print(f"  [{s['start']:.1f}s - {s['end']:.1f}s] {s['text']}")

    # 导出 SRT
    srt_path = str(ROOT / "output" / "生日测试.srt")
    export_srt(segs, srt_path)

    # ---- 2. 根据字幕内容生成信息卡 ----
    # 视频约 21.6s，根据实际字幕时间动态分段
    duration = segs[-1]["end"] if segs else 21.6
    mid = duration / 2

    cards = [
        # 片头大标题卡（前3秒）
        TitleCard(
            big_title="生日\n快乐 🎂",
            highlight_words=["快乐"],
            label="Birthday Video",
            description="用 AI 自动生成字幕与信息卡",
            start_time=0.0,
            end_time=min(3.0, duration * 0.15),
            side="left",
        ),
        # 中段小信息卡
        InfoCard(
            title="AI 字幕生成",
            subtitle="Whisper 自动语音识别",
            label="POWERED BY",
            highlight_words=["AI"],
            start_time=min(3.0, duration * 0.15),
            end_time=mid,
            side=None,  # 人脸检测决定
        ),
        # 后段小信息卡
        InfoCard(
            title="人脸智能定位",
            subtitle="MediaPipe 实时检测，自动避开人物",
            highlight_words=["MediaPipe"],
            start_time=mid,
            end_time=duration - 1.0,
            side=None,
        ),
    ]

    # 高亮关键词（从字幕提取常见词）
    highlight_kw = _extract_keywords(segs)
    print(f"\n  自动高亮词: {highlight_kw}")

    # ---- 3. 逐帧处理 ----
    print(f"\n▶ 步骤2：逐帧处理视频...")
    cap = cv2.VideoCapture(INPUT)
    fps  = cap.get(cv2.CAP_PROP_FPS) or 30
    W    = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H    = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"  {W}x{H} @ {fps:.0f}fps，{total} 帧，{total/fps:.1f}s")

    sub_renderer  = SubtitleRenderer(config, W, H)
    card_renderer = InfoCardRenderer(config, W, H)
    face_tracker  = FaceTracker(config)

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    tmp_out = OUTPUT.replace(".mp4", "_noaudio.mp4")
    writer = cv2.VideoWriter(tmp_out, fourcc, fps, (W, H))

    face_side = "left"
    for idx in range(total):
        ret, frame = cap.read()
        if not ret:
            break
        t = idx / fps

        # 人脸检测（每5帧）
        if idx % 5 == 0:
            face_side = face_tracker.process_frame(frame)

        # 字幕
        text = sub_renderer.get_active_subtitle(segs, t)
        if text:
            frame = sub_renderer.render_frame(frame, text, extra_keywords=highlight_kw)

        # 信息卡
        active = [c for c in cards if c.start_time <= t <= c.end_time]
        if active:
            info_c  = [c for c in active if isinstance(c, InfoCard)]
            title_c = [c for c in active if isinstance(c, TitleCard)]
            for tc in title_c:
                frame = card_renderer.render_frame(frame, [tc], face_side)
            if info_c:
                frame = card_renderer.render_frame_multi(frame, info_c, face_side)

        writer.write(frame)

        if idx % int(fps * 5) == 0:
            print(f"  进度: {t:.0f}s / {total/fps:.0f}s")

    cap.release()
    writer.release()
    face_tracker.close()

    # ---- 4. 合并音频 ----
    print(f"\n▶ 步骤3：合并原始音频...")
    import subprocess, shutil
    if shutil.which("ffmpeg"):
        cmd = [
            "ffmpeg", "-y",
            "-i", tmp_out, "-i", INPUT,
            "-c:v", "copy", "-c:a", "aac",
            "-map", "0:v:0", "-map", "1:a:0",
            "-shortest", OUTPUT,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0:
            print("  音频合并成功 ✅")
        else:
            print(f"  ffmpeg 错误: {r.stderr[-300:]}")
            shutil.copy(tmp_out, OUTPUT)
    else:
        shutil.copy(tmp_out, OUTPUT)
        print("  ffmpeg 未找到，输出无音频版本")

    Path(tmp_out).unlink(missing_ok=True)

    size_mb = Path(OUTPUT).stat().st_size / 1024 / 1024
    print(f"\n✅ 完成！输出: {OUTPUT} ({size_mb:.1f} MB)")
    return segs


def _extract_keywords(segs: list[dict], top_n: int = 5) -> list[str]:
    """从字幕中提取出现频率较高的词（简单实现）"""
    import re
    from collections import Counter
    all_text = "".join(s["text"] for s in segs)
    # 提取2字以上的词（简单切分）
    words = re.findall(r'[\u4e00-\u9fff]{2,4}|[A-Za-z]{2,}', all_text)
    common = Counter(words).most_common(top_n)
    return [w for w, c in common if c >= 1]


if __name__ == "__main__":
    main()
