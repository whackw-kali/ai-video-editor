"""
Whisper 语音转文字模块
优先使用 faster-whisper（无需 PyTorch），回退到 openai-whisper

输出格式（带词级时间戳）：
[
  {
    "start": 0.0, "end": 3.5, "text": "大家好今天是我的生日",
    "words": [
      {"word": "大家好", "start": 0.0, "end": 0.8},
      {"word": "今天",   "start": 0.9, "end": 1.3},
      ...
    ]
  },
  ...
]
"""
import json
from pathlib import Path
from typing import Optional


def transcribe_video(
    video_path: str,
    model_size: str = "base",
    language: Optional[str] = "zh",
    cache_dir: Optional[str] = None,
    word_timestamps: bool = True,   # 默认开启词级时间戳
) -> list[dict]:
    """
    转录视频，返回带词级时间戳的字幕段列表。

    每段格式：
      {"start": float, "end": float, "text": str,
       "words": [{"word": str, "start": float, "end": float}, ...]}
    """
    # ── 缓存检查 ──────────────────────────────────────────────────────────
    if cache_dir:
        cache_path = _get_cache_path(video_path, model_size, language, cache_dir)
        if cache_path.exists():
            print(f"[Whisper] 使用缓存字幕: {cache_path}")
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)

    # ── 转录 ─────────────────────────────────────────────────────────────
    try:
        segments = _transcribe_faster(video_path, model_size, language, word_timestamps)
    except ImportError:
        segments = _transcribe_openai(video_path, model_size, language, word_timestamps)

    print(f"[Whisper] 转录完成，共 {len(segments)} 段字幕")

    # ── 写缓存 ───────────────────────────────────────────────────────────
    if cache_dir:
        cache_path = _get_cache_path(video_path, model_size, language, cache_dir)
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(segments, f, ensure_ascii=False, indent=2)
        print(f"[Whisper] 字幕已缓存至: {cache_path}")

    return segments


def _transcribe_faster(
    video_path: str,
    model_size: str,
    language: Optional[str],
    word_timestamps: bool,
) -> list[dict]:
    """使用 faster-whisper 转录，支持词级时间戳"""
    from faster_whisper import WhisperModel
    print(f"[Whisper] 使用 faster-whisper，模型: {model_size}")
    model = WhisperModel(model_size, device="cpu", compute_type="int8")

    kwargs = {"beam_size": 5, "word_timestamps": word_timestamps}
    if language:
        kwargs["language"] = language

    segs, info = model.transcribe(video_path, **kwargs)
    print(f"[Whisper] 检测语言: {info.language} (置信度 {info.language_probability:.2f})")

    segments = []
    for seg in segs:
        text = seg.text.strip()
        if not text:
            continue

        words = []
        if word_timestamps and seg.words:
            for w in seg.words:
                word_text = w.word.strip()
                if word_text:
                    words.append({
                        "word":  word_text,
                        "start": round(w.start, 3),
                        "end":   round(w.end,   3),
                    })

        segments.append({
            "start": round(seg.start, 3),
            "end":   round(seg.end,   3),
            "text":  text,
            "words": words,
        })
    return segments


def _transcribe_openai(
    video_path: str,
    model_size: str,
    language: Optional[str],
    word_timestamps: bool,
) -> list[dict]:
    """使用 openai-whisper 转录（备用），支持词级时间戳"""
    import whisper
    print(f"[Whisper] 使用 openai-whisper，模型: {model_size}")
    model = whisper.load_model(model_size)

    kwargs = {"task": "transcribe", "word_timestamps": word_timestamps}
    if language:
        kwargs["language"] = language

    result = model.transcribe(video_path, **kwargs)

    segments = []
    for s in result.get("segments", []):
        text = s["text"].strip()
        if not text:
            continue

        words = []
        if word_timestamps and s.get("words"):
            for w in s["words"]:
                word_text = w.get("word", "").strip()
                if word_text:
                    words.append({
                        "word":  word_text,
                        "start": round(float(w["start"]), 3),
                        "end":   round(float(w["end"]),   3),
                    })

        segments.append({
            "start": round(float(s["start"]), 3),
            "end":   round(float(s["end"]),   3),
            "text":  text,
            "words": words,
        })
    return segments


# ── SRT 加载（不含词级，兼容旧格式）─────────────────────────────────────

def load_subtitles_from_srt(srt_path: str) -> list[dict]:
    """加载 SRT 文件，返回字幕段列表（不含词级时间戳）"""
    import re
    segments = []
    with open(srt_path, "r", encoding="utf-8") as f:
        content = f.read()
    for block in content.strip().split("\n\n"):
        lines = block.strip().split("\n")
        if len(lines) < 3:
            continue
        m = re.match(
            r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)",
            lines[1],
        )
        if not m:
            continue
        h1,m1,s1,ms1,h2,m2,s2,ms2 = [int(x) for x in m.groups()]
        start = h1*3600 + m1*60 + s1 + ms1/1000
        end   = h2*3600 + m2*60 + s2 + ms2/1000
        segments.append({
            "start": start,
            "end":   end,
            "text":  " ".join(lines[2:]).strip(),
            "words": [],   # SRT 不含词级时间戳
        })
    return segments


def export_srt(segments: list[dict], output_path: str):
    lines = []
    for i, seg in enumerate(segments, 1):
        lines += [str(i), f"{_fmt(seg['start'])} --> {_fmt(seg['end'])}", seg["text"], ""]
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"[SRT] 已导出: {output_path}")


def _fmt(s: float) -> str:
    h, m = int(s // 3600), int((s % 3600) // 60)
    sec, ms = int(s % 60), int((s - int(s)) * 1000)
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"


def _get_cache_path(video_path, model_size, language, cache_dir) -> Path:
    stem = Path(video_path).stem
    return Path(cache_dir) / f"{stem}_{model_size}_{language or 'auto'}.json"
