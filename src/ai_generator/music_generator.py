"""
自动配乐模块 - MiniMax Music 2.6 API
根据视频字幕内容自动生成匹配的背景音乐，并混入输出视频。

流程：
  1. 分析字幕 → 推断视频情绪/主题
  2. 自动生成 prompt（风格描述）和可选 lyrics（歌词）
  3. 调用 MiniMax music_generation 接口
  4. 下载 mp3 → 用 ffmpeg 按视频时长截取 → 混入输出视频

API 文档：https://api.minimaxi.com/v1/music_generation
"""
import os
import re
import json
import time
import requests
import subprocess
import shutil
from pathlib import Path
from typing import Optional


MINIMAX_API_URL     = "https://api.minimaxi.com/v1/music_generation"
MINIMAX_LYRICS_URL  = "https://api.minimaxi.com/v1/lyrics_generation"
MINIMAX_MODEL       = "music-2.6"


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
    """MiniMax Music 2.6 自动配乐生成器"""

    def __init__(self, api_key: str = None):
        self.api_key = (
            api_key
            or os.environ.get("MINIMAX_API_KEY", "")
        )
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
        volume: float = 0.25,          # 背景音量（0~1，默认25%）
    ) -> str:
        """
        一步完成：分析字幕 → 生成音乐 → 下载到本地。

        Args:
            subtitle_segments:  Whisper 字幕段
            video_duration:     视频时长（秒），用于截取音乐
            output_music_path:  输出 mp3 路径
            style_override:     手动指定风格（否则自动推断）
            with_lyrics:        是否生成带歌词的歌曲（False=纯音乐）
            is_instrumental:    True=纯音乐，False=含人声
            volume:             混入视频时的背景音量

        Returns:
            output_music_path（下载后的本地路径）
        """
        # 1. 分析情绪，生成 prompt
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
            "output_format": "url",
        }

        if is_instrumental:
            payload["is_instrumental"] = True
        elif with_lyrics:
            # 自动生成歌词
            lyrics = self._generate_lyrics(subtitle_segments)
            if lyrics:
                payload["lyrics"] = lyrics
                print(f"[MusicGenerator] 已生成歌词（{len(lyrics)} 字符）")
            else:
                payload["lyrics_optimizer"] = True

        # 3. 调用 API
        print(f"[MusicGenerator] 调用 MiniMax music-2.6 API...")
        response = requests.post(MINIMAX_API_URL, headers=self._headers, json=payload, timeout=120)
        response.raise_for_status()
        result = response.json()

        # 4. 提取音频 URL
        audio_url = self._extract_audio_url(result)
        if not audio_url:
            raise RuntimeError(f"API 未返回音频 URL，响应: {json.dumps(result, ensure_ascii=False)[:500]}")

        print(f"[MusicGenerator] 音频生成成功，下载中...")

        # 5. 下载音频
        self._download(audio_url, output_music_path)
        print(f"[MusicGenerator] 已保存: {output_music_path}")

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

        Args:
            video_path:      原视频（含原声）
            music_path:      背景音乐 mp3
            output_path:     输出视频路径
            video_duration:  视频时长（秒），用于音乐淡出
            music_volume:    背景音乐音量（0~1）
            original_volume: 原声音量（0~1）
            fade_in:         背景音乐淡入时长（秒）
            fade_out:        背景音乐淡出时长（秒）

        Returns:
            output_path
        """
        if not shutil.which("ffmpeg"):
            raise RuntimeError("需要 ffmpeg，请先安装: brew install ffmpeg")

        print(f"[MusicGenerator] 混音中（BGM {music_volume*100:.0f}% / 原声 {original_volume*100:.0f}%）...")

        # ffmpeg 滤镜：原声 + 背景音乐（淡入淡出 + 音量调节）
        # [0:a] 原声, [1:a] 背景音乐
        duration_filter = f",afade=t=out:st={video_duration - fade_out}:d={fade_out}" if video_duration else ""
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
        """调用 MiniMax 歌词生成接口，根据字幕主题生成歌词"""
        theme = self._extract_theme(subtitle_segments)
        payload = {
            "mode": "write_full_song",
            "prompt": theme,
        }
        try:
            r = requests.post(MINIMAX_LYRICS_URL, headers=self._headers, json=payload, timeout=60)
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

        # 关键词匹配
        keyword_map = {
            "生日":   "生日",
            "庆祝":   "生日",
            "快乐":   "生日",
            "教程":   "教程",
            "如何":   "教程",
            "方法":   "教程",
            "AI":     "技术",
            "代码":   "技术",
            "编程":   "技术",
            "GPT":    "技术",
            "加油":   "励志",
            "梦想":   "励志",
            "努力":   "励志",
            "旅行":   "旅行",
            "风景":   "旅行",
        }

        for kw, mood in keyword_map.items():
            if kw in all_text:
                return MOOD_TO_STYLE[mood]

        return MOOD_TO_STYLE["默认"]

    def _extract_theme(self, subtitle_segments: list[dict]) -> str:
        """提取视频主题用于歌词生成"""
        texts = [s["text"] for s in subtitle_segments[:5]]
        return "，".join(texts)[:100]

    # ── 工具方法 ─────────────────────────────────────────────────────────────

    @staticmethod
    def _extract_audio_url(result: dict) -> Optional[str]:
        """从 API 响应中提取音频 URL"""
        # 尝试多种响应结构
        for key_path in [
            ["audio_file"],
            ["data", "audio_file"],
            ["data", "audio"],
            ["music_url"],
            ["url"],
        ]:
            node = result
            for k in key_path:
                node = node.get(k, {}) if isinstance(node, dict) else None
                if node is None:
                    break
            if isinstance(node, str) and node.startswith("http"):
                return node
        return None

    @staticmethod
    def _download(url: str, dest: str):
        """下载文件到本地"""
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        r = requests.get(url, timeout=120, stream=True)
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
