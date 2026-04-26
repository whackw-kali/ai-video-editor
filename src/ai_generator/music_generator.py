"""
自动配乐模块 - MiniMax Music 2.6 API
根据视频字幕内容自动生成匹配的背景音乐，并混入输出视频。

API 说明（来自官方文档）：
  - 接口：https://api.minimaxi.com/v1/music_generation
  - 响应：同步返回，音频以 hex 编码存放在 data.audio 字段
  - 无需轮询，直接等待响应即可（通常 30~120 秒）
"""
import os
import json
import subprocess
import shutil
import binascii
from pathlib import Path
from typing import Optional

import requests


MINIMAX_API_URL    = "https://api.minimaxi.com/v1/music_generation"
MINIMAX_LYRICS_URL = "https://api.minimaxi.com/v1/lyrics_generation"
MINIMAX_MODEL      = "music-2.6"

# 同步接口超时：给足 5 分钟，音乐生成本身需要 30~120 秒
REQUEST_TIMEOUT = 300


# ── 情绪→风格映射表 ───────────────────────────────────────────────────────────
MOOD_TO_STYLE = {
    "教程": "Ambient, Electronic, Soft, Educational, Focus, Lo-fi",
    "励志": "Motivational, Upbeat, Cinematic, Inspiring, Energetic",
    "生日": "Happy, Festive, Pop, Warm, Celebratory, Cheerful",
    "技术": "Electronic, Modern, Minimal, Tech, Focused, Ambient",
    "分享": "Warm, Acoustic, Conversational, Soft Pop, Friendly",
    "旅行": "Cinematic, World Music, Adventure, Uplifting, Orchestral",
    "情感": "Emotional, Soft Piano, Cinematic, Touching, Heartfelt",
    "默认": "Ambient, Soft, Background, Neutral, Modern",
}


class MusicGenerator:
    """MiniMax Music 2.6 自动配乐生成器（同步 API）"""

    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.environ.get("MINIMAX_API_KEY", "")
        if not self.api_key:
            raise ValueError("请提供 MiniMax API Key（api_key 参数或 MINIMAX_API_KEY 环境变量）")

    @property
    def _headers(self):
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }

    # ── 公共接口 ─────────────────────────────────────────────────────────────

    def generate_for_video(
        self,
        subtitle_segments: list[dict],
        video_duration: float,
        output_music_path: str,
        style_override: str = None,
        with_lyrics: bool = False,
        is_instrumental: bool = True,
        volume: float = 0.25,
    ) -> str:
        """
        分析字幕 → 生成音乐 → 保存到本地。

        Args:
            subtitle_segments:  Whisper 字幕段
            video_duration:     视频时长（秒）
            output_music_path:  输出 mp3 路径
            style_override:     手动指定风格（否则自动推断）
            with_lyrics:        是否生成带歌词的歌曲
            is_instrumental:    True=纯音乐，False=含人声
            volume:             混入视频时的背景音量

        Returns:
            output_music_path（生成后的本地路径）
        """
        # 1. 推断风格
        style = style_override or self._infer_style(subtitle_segments)
        print(f"[MusicGenerator] 推断风格: {style}")

        # 2. 构建请求体
        payload = {
            "model": MINIMAX_MODEL,
            "prompt": style,
            "audio_setting": {
                "sample_rate": 44100,
                "bitrate": 256000,
                "format": "mp3",
            },
        }

        if is_instrumental:
            payload["is_instrumental"] = True
        else:
            if with_lyrics:
                lyrics = self._generate_lyrics(subtitle_segments)
                if lyrics:
                    payload["lyrics"] = lyrics
                    print(f"[MusicGenerator] 已生成歌词（{len(lyrics)} 字符）")
                else:
                    payload["lyrics_optimizer"] = True
            else:
                payload["lyrics_optimizer"] = True

        # 3. 调用 API（同步，最多等待 5 分钟）
        print(f"[MusicGenerator] 正在生成音乐，请稍候（最多 5 分钟）...")
        try:
            response = requests.post(
                MINIMAX_API_URL,
                headers=self._headers,
                json=payload,
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
        except requests.exceptions.Timeout:
            raise RuntimeError(
                f"MiniMax API 超时（超过 {REQUEST_TIMEOUT}s），"
                "请检查网络或稍后重试"
            )
        except requests.exceptions.HTTPError as e:
            raise RuntimeError(f"MiniMax API HTTP 错误: {e}\n响应: {response.text[:300]}")

        result = response.json()
        print(f"[MusicGenerator] API 响应: base_resp={result.get('base_resp')}")

        # 4. 检查 API 级别错误
        base_resp = result.get("base_resp", {})
        if base_resp.get("status_code", 0) != 0:
            raise RuntimeError(
                f"MiniMax API 错误: {base_resp.get('status_msg')}\n"
                f"完整响应: {json.dumps(result, ensure_ascii=False)[:500]}"
            )

        # 5. 提取音频（hex 编码）并保存
        audio_hex = result.get("data", {}).get("audio")
        if not audio_hex:
            raise RuntimeError(
                f"API 响应中没有音频数据（data.audio 为空）\n"
                f"完整响应: {json.dumps(result, ensure_ascii=False)[:500]}"
            )

        # 将 hex 解码为二进制，写入 mp3 文件
        Path(output_music_path).parent.mkdir(parents=True, exist_ok=True)
        audio_bytes = binascii.unhexlify(audio_hex)
        with open(output_music_path, "wb") as f:
            f.write(audio_bytes)

        size_kb = len(audio_bytes) / 1024
        duration_s = result.get("extra_info", {}).get("music_duration", 0) / 1000
        print(f"[MusicGenerator] 已保存: {output_music_path} "
              f"({size_kb:.0f} KB, {duration_s:.1f}s)")

        return output_music_path

    def mix_into_video(
        self,
        video_path: str,
        music_path: str,
        output_path: str,
        video_duration: float = None,
        music_volume: float = 0.25,
        original_volume: float = 1.0,
        fade_in: float = 2.0,
        fade_out: float = 3.0,
    ) -> str:
        """
        把背景音乐混入视频（原声保留）。
        """
        if not shutil.which("ffmpeg"):
            raise RuntimeError("需要 ffmpeg，请先安装: brew install ffmpeg")

        print(f"[MusicGenerator] 混音中（BGM {music_volume*100:.0f}% / 原声 {original_volume*100:.0f}%）...")

        duration_filter = (
            f",afade=t=out:st={video_duration - fade_out}:d={fade_out}"
            if video_duration and video_duration > fade_out
            else ""
        )
        filter_complex = (
            f"[1:a]"
            f"afade=t=in:st=0:d={fade_in}"
            f"{duration_filter}"
            f",volume={music_volume}"
            f"[bgm];"
            f"[0:a]volume={original_volume}[orig];"
            f"[orig][bgm]amix=inputs=2:duration=first:dropout_transition=3[out]"
        )

        cmd = [
            "ffmpeg", "-y",
            "-i", video_path,
            "-i", music_path,
            "-filter_complex", filter_complex,
            "-map", "0:v:0",
            "-map", "[out]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-shortest",
            output_path,
        ]

        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"ffmpeg 混音失败: {r.stderr[-500:]}")

        size_mb = Path(output_path).stat().st_size / 1024 / 1024
        print(f"[MusicGenerator] 混音完成: {output_path} ({size_mb:.1f} MB)")
        return output_path

    # ── 歌词生成 ─────────────────────────────────────────────────────────────

    def _generate_lyrics(self, subtitle_segments: list[dict]) -> Optional[str]:
        """调用 MiniMax 歌词生成接口"""
        theme = self._extract_theme(subtitle_segments)
        payload = {"mode": "write_full_song", "prompt": theme}
        try:
            r = requests.post(
                MINIMAX_LYRICS_URL, headers=self._headers,
                json=payload, timeout=60
            )
            r.raise_for_status()
            data = r.json()
            return data.get("lyrics") or data.get("data", {}).get("lyrics")
        except Exception as e:
            print(f"[MusicGenerator] 歌词生成失败 ({e})，使用 lyrics_optimizer 替代")
            return None

    # ── 情绪分析 ─────────────────────────────────────────────────────────────

    def _infer_style(self, subtitle_segments: list[dict]) -> str:
        """根据字幕内容推断音乐风格"""
        all_text = " ".join(s["text"] for s in subtitle_segments)
        keyword_map = {
            "生日": "生日", "庆祝": "生日", "快乐": "生日",
            "教程": "教程", "如何": "教程", "方法": "教程",
            "AI":   "技术", "代码": "技术", "编程": "技术", "GPT": "技术",
            "加油": "励志", "梦想": "励志", "努力": "励志",
            "旅行": "旅行", "风景": "旅行",
        }
        for kw, mood in keyword_map.items():
            if kw in all_text:
                return MOOD_TO_STYLE[mood]
        return MOOD_TO_STYLE["默认"]

    def _extract_theme(self, subtitle_segments: list[dict]) -> str:
        texts = [s["text"] for s in subtitle_segments[:5]]
        return "，".join(texts)[:100]
