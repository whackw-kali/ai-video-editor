"""
生日视频处理 v2：人脸检测 + 信息卡（全功能），字幕用占位 SRT
沙盒网络限制无法下载 Whisper 模型；用户可在自己机器上跑 Whisper 后替换 SRT。
"""
import sys, cv2, subprocess, shutil
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from src.utils.config_loader import load_config
from src.subtitle.subtitle_renderer import SubtitleRenderer
from src.subtitle.whisper_transcriber import export_srt
from src.infocard.card_renderer import InfoCardRenderer
from src.infocard.card_data import InfoCard, TitleCard
from src.face_detect.face_tracker import FaceTracker

INPUT  = "/sessions/happy-great-dirac/mnt/uploads/e90df1aa-fc67-4a76-951d-c64e87390900-1777047186780_生日测试.mov"
OUTPUT = str(ROOT / "output" / "生日测试_output.mp4")


# ── 手工占位字幕（模拟 Whisper 输出，可替换为真实转录）──────────────────
PLACEHOLDER_SUBTITLES = [
    {"start": 0.0,  "end": 3.5,  "text": "大家好，欢迎来到我的生日视频！"},
    {"start": 3.5,  "end": 7.0,  "text": "今天是我的生日，非常开心和大家分享"},
    {"start": 7.0,  "end": 11.0, "text": "感谢每一位朋友的祝福与陪伴"},
    {"start": 11.0, "end": 15.0, "text": "希望新的一年继续努力，继续成长"},
    {"start": 15.0, "end": 18.5, "text": "也祝大家都能实现自己的梦想！"},
    {"start": 18.5, "end": 21.6, "text": "谢谢大家，我们下期见 🎂"},
]

# ── 信息卡配置（生日主题）──────────────────────────────────────────────
CARDS = [
    TitleCard(
        big_title="生日\n快乐！",
        highlight_words=["快乐！"],
        label="Happy Birthday",
        description="感谢每一位朋友的到来",
        start_time=0.0,
        end_time=5.0,
        side="left",
    ),
    InfoCard(
        title="🎂 生日快乐",
        subtitle="愿你的每一天都充满阳光",
        label="WISHES",
        highlight_words=["生日快乐"],
        start_time=5.0,
        end_time=11.0,
        side=None,
    ),
    InfoCard(
        title="新的一岁",
        subtitle="继续努力，继续发光",
        start_time=11.0,
        end_time=16.0,
        side=None,
    ),
    InfoCard(
        title="AI 视频工具",
        subtitle="人脸检测 · 自动字幕 · 动态信息卡",
        label="POWERED BY",
        highlight_words=["AI"],
        start_time=16.0,
        end_time=21.6,
        side=None,
    ),
]

HIGHLIGHT_KW = ["生日快乐", "朋友", "梦想", "AI"]


def main():
    config = load_config()

    # 导出占位 SRT
    srt_path = str(ROOT / "output" / "生日测试.srt")
    export_srt(PLACEHOLDER_SUBTITLES, srt_path)
    print(f"SRT 已导出（占位版，可用 Whisper 替换）: {srt_path}")

    # 打开视频
    cap = cv2.VideoCapture(INPUT)
    fps   = cap.get(cv2.CAP_PROP_FPS) or 30
    W     = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H     = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"\n视频: {W}x{H} @ {fps:.0f}fps，{total}帧，{total/fps:.1f}s")

    sub_renderer  = SubtitleRenderer(config, W, H)
    card_renderer = InfoCardRenderer(config, W, H)
    face_tracker  = FaceTracker(config)

    tmp_out = OUTPUT.replace(".mp4", "_noaudio.mp4")
    fourcc  = cv2.VideoWriter_fourcc(*"mp4v")
    writer  = cv2.VideoWriter(tmp_out, fourcc, fps, (W, H))

    face_side = "left"
    for idx in range(total):
        ret, frame = cap.read()
        if not ret:
            break
        t = idx / fps

        # 人脸检测（每5帧）
        if idx % 5 == 0:
            face_side = face_tracker.process_frame(frame)

        # 字幕叠加
        text = sub_renderer.get_active_subtitle(PLACEHOLDER_SUBTITLES, t)
        if text:
            frame = sub_renderer.render_frame(frame, text, extra_keywords=HIGHLIGHT_KW)

        # 信息卡叠加
        active = [c for c in CARDS if c.start_time <= t <= c.end_time]
        if active:
            info_c  = [c for c in active if isinstance(c, InfoCard)]
            title_c = [c for c in active if isinstance(c, TitleCard)]
            for tc in title_c:
                frame = card_renderer.render_frame(frame, [tc], face_side)
            if info_c:
                frame = card_renderer.render_frame_multi(frame, info_c, face_side)

        writer.write(frame)

        if idx % int(fps * 5) == 0:
            print(f"  进度: {t:.0f}s / {total/fps:.0f}s  (人脸在: {face_side}侧)")

    cap.release()
    writer.release()
    face_tracker.close()

    # 合并原始音频
    print("\n合并音频...")
    if shutil.which("ffmpeg"):
        cmd = ["ffmpeg", "-y",
               "-i", tmp_out, "-i", INPUT,
               "-c:v", "copy", "-c:a", "aac",
               "-map", "0:v:0", "-map", "1:a:0",
               "-shortest", OUTPUT]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0:
            print("音频合并成功 ✅")
        else:
            print(f"ffmpeg 报错: {r.stderr[-200:]}")
            shutil.copy(tmp_out, OUTPUT)
    else:
        shutil.copy(tmp_out, OUTPUT)

    Path(tmp_out).unlink(missing_ok=True)

    mb = Path(OUTPUT).stat().st_size / 1024 / 1024
    print(f"\n✅ 完成！输出: {OUTPUT} ({mb:.1f} MB)")

    # 提取关键帧预览
    _save_previews()


def _save_previews():
    cap = cv2.VideoCapture(OUTPUT)
    fps = cap.get(cv2.CAP_PROP_FPS)
    for t, name in [(1, "result_1s"), (6, "result_6s"), (12, "result_12s"), (18, "result_18s")]:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ret, f = cap.read()
        if ret:
            cv2.imwrite(str(ROOT / "output" / f"{name}.png"), f)
    cap.release()
    print("预览帧已保存")


if __name__ == "__main__":
    main()
