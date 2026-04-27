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
import re
from pathlib import Path
from typing import Optional
from difflib import SequenceMatcher
import yaml

_COMMON_TRANSCRIPT_REPAIRS = {
    "歌颜": "格言",
    "歌言": "格言",
    "歌就言": "格言",
}


def transcribe_video(
    video_path: str,
    model_size: str = "medium",
    language: Optional[str] = "zh",
    cache_dir: Optional[str] = None,
    word_timestamps: bool = True,   # 默认开启词级时间戳
    merge_short_segments: bool = True,
    min_segment_duration: float = 0.6,
    max_merge_gap: float = 0.18,
) -> list[dict]:
    """
    转录视频，返回带词级时间戳的字幕段列表。

    每段格式：
      {"start": float, "end": float, "text": str,
       "words": [{"word": str, "start": float, "end": float}, ...]}
    """
    # ── 缓存检查 ──────────────────────────────────────────────────────────
    if cache_dir:
        cache_path = _get_cache_path(
            video_path,
            model_size,
            language,
            cache_dir,
            word_timestamps=word_timestamps,
            merge_short_segments=merge_short_segments,
            min_segment_duration=min_segment_duration,
            max_merge_gap=max_merge_gap,
        )
        if cache_path.exists():
            print(f"[Whisper] 使用缓存字幕: {cache_path}")
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)

    # ── 转录 ─────────────────────────────────────────────────────────────
    try:
        segments = _transcribe_faster(video_path, model_size, language, word_timestamps)
    except ImportError:
        segments = _transcribe_openai(video_path, model_size, language, word_timestamps)

    if merge_short_segments:
        segments = _merge_short_segments(
            segments,
            min_segment_duration=min_segment_duration,
            max_merge_gap=max_merge_gap,
        )

    print(f"[Whisper] 转录完成，共 {len(segments)} 段字幕")

    # ── 写缓存 ───────────────────────────────────────────────────────────
    if cache_dir:
        cache_path = _get_cache_path(
            video_path,
            model_size,
            language,
            cache_dir,
            word_timestamps=word_timestamps,
            merge_short_segments=merge_short_segments,
            min_segment_duration=min_segment_duration,
            max_merge_gap=max_merge_gap,
        )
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


# ── AI 字幕校正 ──────────────────────────────────────────────────────────

def correct_subtitles(
    segments: list[dict],
    api_key: str,
    provider: str = "deepseek",
    context_hint: str = "",
) -> list[dict]:
    """
    用 AI 对 Whisper 转录结果做后处理校正。
    修正错别字、专有名词、断句等问题，时间戳保持不变。

    Args:
        segments:     Whisper 输出的字幕段列表
        api_key:      AI API Key（DeepSeek / OpenAI / Qwen）
        provider:     服务商（deepseek / openai / qwen）
        context_hint: 视频背景提示（如"这是一个 AI 技术教程"），提升专有名词准确率

    Returns:
        校正后的字幕段列表（仅 text 字段更新，时间戳不变）
    """
    if not segments or not api_key:
        return segments

    PROVIDERS = {
        "deepseek": ("https://api.deepseek.com/v1",       "deepseek-chat"),
        "openai":   ("https://api.openai.com/v1",          "gpt-4o-mini"),
        "qwen":     ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus"),
    }
    base_url, model = PROVIDERS.get(provider, PROVIDERS["deepseek"])

    # 把全部字幕拼成一段文本，每行带编号
    lines = [f"[{i}] {s['text']}" for i, s in enumerate(segments)]
    subtitle_block = "\n".join(lines)

    system_prompt = """你是专业的字幕校对员。
用户会提供 Whisper 自动转录的字幕，可能包含：错别字、同音字错误、专有名词识别错误、断句不自然等。
请仔细校对并修正，保持每行的编号格式不变，只修改文字内容。
注意：
- 只修正明显错误，不要改变原意
- 保留原有标点和语气
- 人名、品牌名、产品名、技术术语如果能从上下文明显判断，应直接改正为正确写法
- 只有在完全无法判断时，才保持原样
- 每行必须以 [数字] 开头，格式严格保持"""

    user_prompt = f"""请校对以下字幕转录文本：
{('背景提示：' + context_hint + chr(10)) if context_hint else ''}
{subtitle_block}

输出格式：每行 [编号] 校正后文字，保持原有行数不变。"""

    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key, base_url=base_url)
        print(f"[Whisper] AI 字幕校正中（{provider}）...")
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_prompt},
            ],
            temperature=0.1,
            max_tokens=4000,
        )
        corrected_text = resp.choices[0].message.content.strip()
        print(f"[Whisper] AI 校正完成，tokens: {resp.usage.total_tokens}")
    except Exception as e:
        print(f"[Whisper] AI 校正失败（{e}），保留原始转录")
        return segments

    # 解析输出，提取每行校正文字
    corrected_segments = list(segments)  # 浅拷贝
    for line in corrected_text.splitlines():
        line = line.strip()
        m = re.match(r'\[(\d+)\]\s*(.*)', line)
        if m:
            idx  = int(m.group(1))
            text = m.group(2).strip()
            if 0 <= idx < len(corrected_segments) and text:
                corrected_segments[idx] = {**corrected_segments[idx], "text": text}

    # 统计修改了多少句
    changed = sum(
        1 for a, b in zip(segments, corrected_segments)
        if a["text"] != b["text"]
    )
    print(f"[Whisper] 共校正 {changed}/{len(segments)} 段字幕")
    return corrected_segments


def correct_subtitles_with_terms(
    segments: list[dict],
    terms: list[str],
) -> list[dict]:
    """
    用已知术语/人名对字幕做轻量自动修正。
    这是关键词驱动的转录纠正，不是在卡片层把谐音硬判成实体。
    """
    if not segments:
        return segments
    if not terms:
        repaired_only = [_repair_segment(seg) for seg in segments]
        changed = sum(1 for before, after in zip(segments, repaired_only) if before.get("text", "") != after.get("text", ""))
        if changed:
            print(f"[Whisper] 常见错词修正 {changed}/{len(segments)} 段字幕")
        return repaired_only

    normalized_terms = []
    seen = set()
    for term in terms:
        t = _norm_term(term)
        if len(t) < 2 or t in seen:
            continue
        seen.add(t)
        normalized_terms.append((term.strip(), t))

    corrected = []
    changed = 0

    for seg in segments:
        words = list(seg.get("words") or [])
        text = _repair_transcript_text(seg.get("text", ""))
        best = None

        for term, norm_term in normalized_terms:
            candidate = _best_term_window(words, text, norm_term)
            if candidate and (best is None or candidate["score"] > best["score"]):
                best = {"term": term, **candidate}

        if not best:
            repaired_seg = _repair_segment(seg)
            if repaired_seg["text"] != seg.get("text", ""):
                changed += 1
            corrected.append(repaired_seg)
            continue

        if words and best["kind"] == "words":
            start_idx = best["start_idx"]
            end_idx = best["end_idx"]
            new_words = (
                words[:start_idx]
                + [{
                    "word": best["term"],
                    "start": words[start_idx]["start"],
                    "end": words[end_idx]["end"],
                }]
                + words[end_idx + 1:]
            )
            new_text = "".join(w["word"] for w in new_words)
            corrected.append(_repair_segment({**seg, "text": new_text, "words": new_words}))
        else:
            corrected.append(_repair_segment({**seg, "text": best["term"], "words": words}))
        changed += 1

    if changed:
        print(f"[Whisper] 术语自动修正 {changed}/{len(segments)} 段字幕")
    return corrected


def load_known_terms(dictionary_path: str | None) -> list[str]:
    """加载 YAML / TXT 实体词典。"""
    if not dictionary_path:
        return []

    path = Path(dictionary_path)
    if not path.exists():
        return []

    try:
        if path.suffix.lower() in {".yaml", ".yml"}:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            terms: list[str] = []
            if isinstance(data, dict):
                for value in data.values():
                    if isinstance(value, list):
                        terms.extend(str(item).strip() for item in value if str(item).strip())
            elif isinstance(data, list):
                terms.extend(str(item).strip() for item in data if str(item).strip())
            return _dedupe_terms(terms)

        return _dedupe_terms([
            line.strip()
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ])
    except Exception as e:
        print(f"[Whisper] 词典加载失败（{path}）：{e}")
        return []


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


def _smart_join_text(left: str, right: str) -> str:
    left = (left or "").strip()
    right = (right or "").strip()
    if not left:
        return right
    if not right:
        return left

    if left[-1].isspace() or right[0].isspace():
        return f"{left}{right}".strip()

    if re.match(r"[A-Za-z0-9]", left[-1]) and re.match(r"[A-Za-z0-9]", right[0]):
        return f"{left} {right}"

    return f"{left}{right}"


def _merge_two_segments(left: dict, right: dict) -> dict:
    left_words = list(left.get("words") or [])
    right_words = list(right.get("words") or [])
    return {
        "start": round(float(left.get("start", 0.0)), 3),
        "end": round(float(right.get("end", left.get("end", 0.0))), 3),
        "text": _smart_join_text(left.get("text", ""), right.get("text", "")),
        "words": left_words + right_words,
    }


def _merge_short_segments(
    segments: list[dict],
    min_segment_duration: float = 0.6,
    max_merge_gap: float = 0.18,
) -> list[dict]:
    if not segments:
        return segments

    merged: list[dict] = []
    current = dict(segments[0])
    merge_count = 0

    def _duration(seg: dict) -> float:
        return float(seg.get("end", 0.0)) - float(seg.get("start", 0.0))

    for next_seg in segments[1:]:
        gap = float(next_seg.get("start", 0.0)) - float(current.get("end", 0.0))
        current_short = _duration(current) < min_segment_duration
        next_short = _duration(next_seg) < min_segment_duration

        if gap <= max_merge_gap and (current_short or next_short):
            current = _merge_two_segments(current, next_seg)
            merge_count += 1
            continue

        merged.append(current)
        current = dict(next_seg)

    merged.append(current)

    if merge_count:
        print(f"[Whisper] 已合并 {merge_count} 处过短字幕碎段")
    return merged


def _get_cache_path(
    video_path,
    model_size,
    language,
    cache_dir,
    word_timestamps: bool = True,
    merge_short_segments: bool = True,
    min_segment_duration: float = 0.6,
    max_merge_gap: float = 0.18,
) -> Path:
    stem = Path(video_path).stem
    wt_flag = "wt1" if word_timestamps else "wt0"
    merge_flag = "ms1" if merge_short_segments else "ms0"
    min_ms = int(round(min_segment_duration * 1000))
    gap_ms = int(round(max_merge_gap * 1000))
    return Path(cache_dir) / (
        f"{stem}_{model_size}_{language or 'auto'}_"
        f"{wt_flag}_{merge_flag}_{min_ms}_{gap_ms}.json"
    )


def _norm_term(text: str) -> str:
    text = (text or "").strip().lower()
    text = text.replace(" ", "")
    return text


def _repair_transcript_text(text: str) -> str:
    repaired = (text or "").strip()
    for source, target in _COMMON_TRANSCRIPT_REPAIRS.items():
        repaired = repaired.replace(source, target)
    return repaired


def _repair_segment(seg: dict) -> dict:
    text = _repair_transcript_text(seg.get("text", ""))
    if not seg.get("words"):
        return {**seg, "text": text}

    new_words = []
    changed_words = False
    for word in seg.get("words") or []:
        repaired_word = _repair_transcript_text(word.get("word", ""))
        if repaired_word != word.get("word", ""):
            changed_words = True
            new_words.append({**word, "word": repaired_word})
        else:
            new_words.append(word)
    if changed_words:
        text = "".join(w.get("word", "") for w in new_words).strip() or text
    return {**seg, "text": text, "words": new_words}


def _dedupe_terms(terms: list[str]) -> list[str]:
    seen = set()
    unique = []
    for term in terms:
        cleaned = (term or "").strip()
        norm = _norm_term(cleaned)
        if len(norm) < 2 or norm in seen:
            continue
        seen.add(norm)
        unique.append(cleaned)
    return unique


def _best_term_window(words: list[dict], text: str, norm_term: str):
    best = None

    if words:
        is_ascii = norm_term.isascii()
        if is_ascii:
            min_width = 1
        elif len(norm_term) >= 3:
            min_width = len(norm_term)
        else:
            min_width = 2
        max_width = min(len(words), len(norm_term) + 1)
        for width in range(min_width, max_width + 1):
            for idx in range(0, len(words) - width + 1):
                chunk = "".join((w.get("word") or "") for w in words[idx: idx + width]).strip()
                if not chunk:
                    continue
                norm_chunk = _norm_term(chunk)
                ratio = SequenceMatcher(None, norm_chunk, norm_term).ratio()
                threshold = 0.55 if is_ascii else 0.4
                if len(norm_term) >= 3 and not is_ascii:
                    threshold = 0.4
                if ratio < threshold:
                    continue
                # 更偏向真正的实体词窗：
                # 1. 惩罚把“这边 / 大家看 / 在这里”之类前缀一并吞进来
                # 2. 惩罚比术语更宽的窗口，优先精确命中实体本身
                extra_width = max(0, width - len(norm_term))
                score = (
                    ratio
                    - idx * 0.015
                    - extra_width * 0.03
                    + (0.05 if width <= len(norm_term) + 1 else 0.0)
                )
                candidate = {
                    "kind": "words",
                    "score": score,
                    "start_idx": idx,
                    "end_idx": idx + width - 1,
                }
                if best is None or candidate["score"] > best["score"]:
                    best = candidate

    return best
