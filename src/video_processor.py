"""
视频处理核心引擎 v2
完整流水线：字幕 + 信息卡（淡入淡出）+ 人脸检测 + 手势检测
"""
import cv2
import subprocess
import shutil
import numpy as np
from pathlib import Path
from typing import Union
from tqdm import tqdm

from src.subtitle.subtitle_renderer import SubtitleRenderer
from src.infocard.card_renderer import InfoCardRenderer
from src.infocard.card_data import InfoCard, TitleCard
from src.face_detect.face_tracker import FaceTracker
from src.face_detect.gesture_tracker import GestureTracker
from src.utils.animation import AnimationEngine


class VideoProcessor:
    """完整视频处理流水线"""

    def __init__(self, config: dict):
        self.config = config
        self.output_cfg = config.get("output", {})

    def process(
        self,
        input_path: str,
        output_path: str,
        subtitle_segments: list[dict] = None,
        cards: list[Union[InfoCard, TitleCard]] = None,
        highlight_keywords: list[str] = None,
        progress_callback=None,   # fn(pct: float, msg: str) 供 Gradio UI 用
    ):
        input_path  = str(input_path)
        output_path = str(output_path)
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        cap = cv2.VideoCapture(input_path)
        if not cap.isOpened():
            raise RuntimeError(f"无法打开视频: {input_path}")

        fps          = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        print(f"[VideoProcessor] {w}x{h} @ {fps:.1f}fps，共 {total_frames} 帧")

        # 初始化各模块
        subtitle_renderer = SubtitleRenderer(self.config, w, h)
        card_renderer     = InfoCardRenderer(self.config, w, h)
        face_tracker      = FaceTracker(self.config)
        gesture_tracker   = GestureTracker(self.config)
        anim_engine       = AnimationEngine()

        tmp_output = output_path.replace(".mp4", "_noaudio.mp4")
        fourcc     = cv2.VideoWriter_fourcc(*"mp4v")
        out_fps    = self.output_cfg.get("fps", fps)
        writer     = cv2.VideoWriter(tmp_output, fourcc, out_fps, (w, h))

        face_side      = self.config.get("face_detection", {}).get("default_side", "left")
        gesture_offset = 0
        prev_text      = ""
        text_change_t  = 0.0

        with tqdm(total=total_frames, desc="处理帧", unit="f") as pbar:
            for frame_idx in range(total_frames):
                ret, frame = cap.read()
                if not ret:
                    break

                current_time = frame_idx / fps

                # ── 1. 人脸 + 手势检测（每5帧）────────────────────────
                if frame_idx % 5 == 0:
                    face_side      = face_tracker.process_frame(frame)
                    gesture_offset = gesture_tracker.process_frame(frame)

                # ── 2. 字幕渲染 ─────────────────────────────────────
                if subtitle_segments:
                    seg = subtitle_renderer.get_active_subtitle(
                        subtitle_segments, current_time
                    )
                    # 兼容新格式（dict）和旧格式（str）
                    if isinstance(seg, dict):
                        text = seg.get("text")
                    else:
                        text = seg

                    if text != prev_text:
                        text_change_t = current_time
                        prev_text = text

                    if text:
                        sub_alpha = anim_engine.get_subtitle_alpha(
                            text, prev_text,
                            current_time - text_change_t,
                            fade_duration=0.15,
                        )
                        frame = subtitle_renderer.render_frame(
                            frame, text,
                            extra_keywords=highlight_keywords,
                            alpha=sub_alpha,
                            words=seg.get("words") if isinstance(seg, dict) else None,
                            current_time=current_time,
                        )

                # ── 3. 信息卡渲染 ────────────────────────────────────
                if cards:
                    active = [c for c in cards if c.start_time <= current_time <= c.end_time]

                    # 计算每张卡的 alpha（含淡入淡出）
                    alphas = {id(c): anim_engine.get_alpha(c, current_time) for c in active}

                    info_cards  = [c for c in active if isinstance(c, InfoCard)]
                    title_cards = [c for c in active if isinstance(c, TitleCard)]

                    for tc in title_cards:
                        frame = card_renderer.render_frame(
                            frame, [tc], face_side, alphas, gesture_offset
                        )
                    if info_cards:
                        frame = card_renderer.render_frame_multi(
                            frame, info_cards, face_side, alphas, gesture_offset
                        )

                writer.write(frame)
                pbar.update(1)

                if progress_callback and frame_idx % 30 == 0:
                    pct = frame_idx / total_frames
                    progress_callback(pct, f"处理中 {current_time:.1f}s / {total_frames/fps:.1f}s")

        cap.release()
        writer.release()
        face_tracker.close()
        gesture_tracker.close()

        if progress_callback:
            progress_callback(0.95, "合并音频中...")

        self._merge_audio(input_path, tmp_output, output_path)
        Path(tmp_output).unlink(missing_ok=True)

        if progress_callback:
            progress_callback(1.0, "完成！")

        print(f"[VideoProcessor] ✅ 完成！输出: {output_path}")

    def _merge_audio(self, original: str, video_noaudio: str, output: str):
        if not shutil.which("ffmpeg"):
            shutil.copy(video_noaudio, output)
            return
        cmd = [
            "ffmpeg", "-y",
            "-i", video_noaudio, "-i", original,
            "-c:v", "copy", "-c:a", self.output_cfg.get("audio_codec", "aac"),
            "-map", "0:v:0", "-map", "1:a:0",
            "-shortest", output,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"[ffmpeg] 警告: {r.stderr[-300:]}")
            shutil.copy(video_noaudio, output)
