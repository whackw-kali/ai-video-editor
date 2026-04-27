from __future__ import annotations

import math
import re
import shutil
import subprocess
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Callable

from pydub import AudioSegment, silence


ProgressCallback = Callable[[float, str], None]


MODE_PRESETS = {
    "natural": {
        "min_silence_ms": 700,
        "silence_thresh_offset": 18,
        "keep_head_ms": 140,
        "keep_tail_ms": 160,
        "merge_gap_ms": 220,
        "repeat_gap_s": 1.4,
        "repeat_similarity": 0.84,
        "repeat_keep_later_bias": 0.88,
        "repeat_lead_ms": 120,
        "repeat_tail_ms": 100,
        "transition_s": 0.10,
    },
    "tight": {
        "min_silence_ms": 480,
        "silence_thresh_offset": 16,
        "keep_head_ms": 90,
        "keep_tail_ms": 110,
        "merge_gap_ms": 160,
        "repeat_gap_s": 1.7,
        "repeat_similarity": 0.80,
        "repeat_keep_later_bias": 0.82,
        "repeat_lead_ms": 90,
        "repeat_tail_ms": 80,
        "transition_s": 0.08,
    },
}


@dataclass
class PreprocessResult:
    video_path: str
    edited: bool
    report: str
    silence_cuts: int = 0
    repeat_cuts: int = 0
    removed_seconds: float = 0.0


def _normalize_text(text: str) -> str:
    value = (text or "").strip().lower()
    value = re.sub(r"[，。、“”‘’：:；;,.!?？！\-\s]+", "", value)
    value = value.replace("嗯", "").replace("啊", "").replace("呃", "")
    value = value.replace("这个", "").replace("就是", "")
    return value


def _merge_ranges(ranges_ms: list[tuple[int, int]], max_gap_ms: int, total_ms: int) -> list[tuple[int, int]]:
    if not ranges_ms:
        return [(0, total_ms)]
    merged: list[list[int]] = []
    for start, end in sorted(ranges_ms):
        start = max(0, start)
        end = min(total_ms, end)
        if not merged:
            merged.append([start, end])
            continue
        prev = merged[-1]
        if start - prev[1] <= max_gap_ms:
            prev[1] = max(prev[1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged if end - start > 0]


def _subtract_ranges(base_ranges_ms: list[tuple[int, int]], cut_ranges_ms: list[tuple[int, int]]) -> list[tuple[int, int]]:
    result = list(base_ranges_ms)
    for cut_start, cut_end in sorted(cut_ranges_ms):
        next_ranges: list[tuple[int, int]] = []
        for start, end in result:
            if cut_end <= start or cut_start >= end:
                next_ranges.append((start, end))
                continue
            if cut_start > start:
                next_ranges.append((start, cut_start))
            if cut_end < end:
                next_ranges.append((cut_end, end))
        result = [(s, e) for s, e in next_ranges if e - s > 0]
    return result


def _detect_keep_ranges(audio: AudioSegment, mode: str) -> tuple[list[tuple[int, int]], int]:
    cfg = MODE_PRESETS[mode]
    total_ms = len(audio)
    if total_ms <= 0:
        return [(0, 0)], 0

    base_dbfs = audio.dBFS if not math.isinf(audio.dBFS) else -38.0
    silence_thresh = base_dbfs - cfg["silence_thresh_offset"]
    silence_thresh = max(silence_thresh, -50.0)
    nonsilent = silence.detect_nonsilent(
        audio,
        min_silence_len=cfg["min_silence_ms"],
        silence_thresh=silence_thresh,
        seek_step=10,
    )
    if not nonsilent:
        return [(0, total_ms)], 0

    padded = [
        (
            max(0, start - cfg["keep_head_ms"]),
            min(total_ms, end + cfg["keep_tail_ms"]),
        )
        for start, end in nonsilent
    ]
    merged = _merge_ranges(padded, cfg["merge_gap_ms"], total_ms)
    silence_cuts = max(0, len(merged) - 1)
    return merged, silence_cuts


def _detect_repeat_cuts(subtitle_segments: list[dict] | None, mode: str, total_ms: int) -> list[tuple[int, int]]:
    if not subtitle_segments:
        return []
    cfg = MODE_PRESETS[mode]
    cuts: list[tuple[int, int]] = []
    usable = [seg for seg in subtitle_segments if (seg.get("text") or "").strip()]
    for prev, curr in zip(usable, usable[1:]):
        prev_text = _normalize_text(prev.get("text", ""))
        curr_text = _normalize_text(curr.get("text", ""))
        if not prev_text or not curr_text:
            continue
        gap_s = float(curr.get("start", 0.0)) - float(prev.get("end", 0.0))
        if gap_s < -0.2 or gap_s > cfg["repeat_gap_s"]:
            continue
        similarity = SequenceMatcher(None, prev_text, curr_text).ratio()
        if prev_text in curr_text or curr_text in prev_text:
            similarity = max(similarity, 0.92)
        if similarity < cfg["repeat_similarity"]:
            continue
        if len(curr_text) < max(2, int(len(prev_text) * cfg["repeat_keep_later_bias"])):
            continue
        cut_start = max(0, int(float(prev.get("start", 0.0)) * 1000) - cfg["repeat_lead_ms"])
        cut_end = min(total_ms, int(float(prev.get("end", 0.0)) * 1000) + cfg["repeat_tail_ms"])
        if cut_end - cut_start >= 180:
            cuts.append((cut_start, cut_end))
    return cuts


def _ranges_to_seconds(ranges_ms: list[tuple[int, int]]) -> list[tuple[float, float]]:
    return [(start / 1000.0, end / 1000.0) for start, end in ranges_ms if end > start]


def _build_concat_filter(ranges_s: list[tuple[float, float]]) -> tuple[str, str, str]:
    parts: list[str] = []
    labels: list[str] = []
    for idx, (start, end) in enumerate(ranges_s):
        parts.append(f"[0:v]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS[v{idx}]")
        parts.append(f"[0:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS[a{idx}]")
        labels.extend([f"[v{idx}]", f"[a{idx}]"])
    parts.append(f"{''.join(labels)}concat=n={len(ranges_s)}:v=1:a=1[vout][aout]")
    return ";".join(parts), "[vout]", "[aout]"


def _build_transition_filter(ranges_s: list[tuple[float, float]], transition_s: float) -> tuple[str, str, str]:
    durations = [end - start for start, end in ranges_s]
    if len(ranges_s) <= 1 or any(duration <= transition_s + 0.06 for duration in durations):
        return _build_concat_filter(ranges_s)

    parts: list[str] = []
    for idx, (start, end) in enumerate(ranges_s):
        parts.append(f"[0:v]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS[v{idx}]")
        parts.append(f"[0:a]atrim=start={start:.3f}:end={end:.3f},asetpts=PTS-STARTPTS[a{idx}]")

    prev_v = "v0"
    prev_a = "a0"
    acc = durations[0]
    for idx in range(1, len(ranges_s)):
        offset = max(acc - transition_s, 0.0)
        parts.append(
            f"[{prev_v}][v{idx}]xfade=transition=fade:duration={transition_s:.3f}:offset={offset:.3f}[vx{idx}]"
        )
        parts.append(
            f"[{prev_a}][a{idx}]acrossfade=d={transition_s:.3f}:c1=tri:c2=tri[ax{idx}]"
        )
        prev_v = f"vx{idx}"
        prev_a = f"ax{idx}"
        acc = acc + durations[idx] - transition_s
    return ";".join(parts), f"[{prev_v}]", f"[{prev_a}]"


def preprocess_video_for_pacing(
    input_path: str,
    subtitle_segments: list[dict] | None,
    output_path: str,
    mode: str = "off",
    transition_mode: str = "auto",
    progress_callback: ProgressCallback | None = None,
) -> PreprocessResult:
    if mode == "off":
        return PreprocessResult(video_path=input_path, edited=False, report="")

    if mode not in MODE_PRESETS:
        raise ValueError(f"Unsupported preprocess mode: {mode}")
    if not shutil.which("ffmpeg"):
        return PreprocessResult(video_path=input_path, edited=False, report="⚠️ 未找到 ffmpeg，已跳过节奏优化")

    if progress_callback:
        progress_callback(0.0, "✂️ 分析停顿与重复片段...")

    try:
        audio = AudioSegment.from_file(input_path)
    except Exception:
        return PreprocessResult(video_path=input_path, edited=False, report="⚠️ 无法解析音轨，已跳过节奏优化")
    total_ms = len(audio)
    if total_ms <= 0:
        return PreprocessResult(video_path=input_path, edited=False, report="⚠️ 视频无可分析音轨，已跳过节奏优化")

    keep_ranges_ms, silence_cuts = _detect_keep_ranges(audio, mode)
    repeat_cuts = _detect_repeat_cuts(subtitle_segments, mode, total_ms)
    repeat_count = len(repeat_cuts)
    if repeat_cuts:
        keep_ranges_ms = _subtract_ranges(keep_ranges_ms, repeat_cuts)
        keep_ranges_ms = _merge_ranges(keep_ranges_ms, MODE_PRESETS[mode]["merge_gap_ms"], total_ms)

    keep_ranges_ms = [(s, e) for s, e in keep_ranges_ms if e - s >= 180]
    if not keep_ranges_ms:
        keep_ranges_ms = [(0, total_ms)]

    kept_ms = sum(end - start for start, end in keep_ranges_ms)
    removed_ms = max(0, total_ms - kept_ms)
    if removed_ms < 350:
        return PreprocessResult(
            video_path=input_path,
            edited=False,
            report="✂️ 节奏优化：未发现值得裁剪的明显停顿或重复",
        )

    ranges_s = _ranges_to_seconds(keep_ranges_ms)
    use_transition = transition_mode == "auto" and len(ranges_s) > 1
    if use_transition:
        filter_complex, vmap, amap = _build_transition_filter(ranges_s, MODE_PRESETS[mode]["transition_s"])
    else:
        filter_complex, vmap, amap = _build_concat_filter(ranges_s)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-i", input_path,
        "-filter_complex", filter_complex,
        "-map", vmap, "-map", amap,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-movflags", "+faststart",
        output_path,
    ]
    if progress_callback:
        progress_callback(0.45, "✂️ 正在重组视频节奏...")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        err = (proc.stderr or "")[-400:]
        return PreprocessResult(video_path=input_path, edited=False, report=f"⚠️ 节奏优化失败，已回退原视频：{err}")

    report = (
        f"✂️ 智能节奏优化：删除静音切口 {silence_cuts} 处，"
        f"重复片段 {repeat_count} 处，压缩约 {removed_ms / 1000.0:.1f}s"
    )
    if use_transition:
        report += "，已自动补轻转场"

    return PreprocessResult(
        video_path=output_path,
        edited=True,
        report=report,
        silence_cuts=silence_cuts,
        repeat_cuts=repeat_count,
        removed_seconds=removed_ms / 1000.0,
    )
