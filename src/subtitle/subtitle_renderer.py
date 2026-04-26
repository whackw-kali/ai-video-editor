"""
字幕渲染模块
- 深色半透明底栏 + 白色中文字幕
- 关键词自动青色高亮
- 词级 KTV 逐字高亮：已说完=白色，当前词=青色，未说=灰色
- 逐帧叠加到 numpy frame 上
"""
import re
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from typing import Optional

from src.utils.font_helper import get_font, get_text_size, DualFont


class SubtitleRenderer:
    """将字幕段渲染叠加到视频帧上"""

    def __init__(self, config: dict, video_width: int, video_height: int):
        cfg = config.get("subtitle", {})
        self.w = video_width
        self.h = video_height

        self.font_size      = cfg.get("font_size", 36)
        self.font_color     = tuple(cfg.get("font_color",      [255, 255, 255]))
        self.highlight_color = tuple(cfg.get("highlight_color", [0, 212, 255]))
        self.bg_color       = tuple(cfg.get("bg_color",        [15, 15, 20]))
        self.bg_alpha       = cfg.get("bg_alpha", 0.82)
        self.bar_height_ratio = cfg.get("bar_height_ratio", 0.10)
        self.padding_x      = cfg.get("padding_x", 40)
        self.padding_y      = cfg.get("padding_y", 12)
        self.max_chars      = cfg.get("max_chars_per_line", 28)
        self.line_gap       = cfg.get("line_gap", 8)
        self.highlight_keywords = cfg.get("highlight_keywords", [])
        self.karaoke_mode   = cfg.get("karaoke_mode", True)   # 默认开启 KTV 模式
        self.spoken_color   = tuple(cfg.get("spoken_color", self.font_color))
        self.upcoming_color = tuple(cfg.get("upcoming_color", self._blend(self.font_color, self.bg_color, 0.42)))

        self.bar_height = int(self.h * self.bar_height_ratio)
        self.font       = get_font(self.font_size)
        self.bar_y      = self.h - self.bar_height

    @staticmethod
    def _blend(base: tuple[int, int, int], overlay: tuple[int, int, int], ratio: float) -> tuple[int, int, int]:
        ratio = max(0.0, min(1.0, ratio))
        return tuple(
            int(round(base[i] * (1.0 - ratio) + overlay[i] * ratio))
            for i in range(3)
        )

    # ── 公共接口 ─────────────────────────────────────────────────────────

    def render_frame(
        self,
        frame: np.ndarray,
        text: str,
        extra_keywords: Optional[list[str]] = None,
        alpha: float = 1.0,
        words: Optional[list[dict]] = None,
        current_time: float = 0.0,
    ) -> np.ndarray:
        """
        在 frame 底部渲染字幕条。

        Args:
            frame:        BGR numpy array
            text:         当前字幕文本
            extra_keywords: 额外高亮关键词
            alpha:        整体透明度（淡入淡出）
            words:        词级时间戳列表（来自 Whisper）
            current_time: 当前视频时间（秒），用于 KTV 定位当前词

        Returns:
            处理后的 BGR numpy array
        """
        if not text or not text.strip():
            return frame

        keywords = list(self.highlight_keywords)
        if extra_keywords:
            keywords.extend(extra_keywords)

        # 转 PIL (RGB)
        pil_img = Image.fromarray(frame[..., ::-1])
        overlay = pil_img.copy().convert("RGBA")

        # 底栏
        bar_layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        bar_draw  = ImageDraw.Draw(bar_layer)
        bar_draw.rectangle(
            [(0, self.bar_y), (self.w, self.h)],
            fill=(*self.bg_color, int(self.bg_alpha * alpha * 255)),
        )
        overlay = Image.alpha_composite(overlay, bar_layer)

        draw = ImageDraw.Draw(overlay)

        # KTV 模式：有词级数据时使用逐字渲染
        if self.karaoke_mode and words:
            self._draw_karaoke(draw, text, words, current_time, alpha)
        else:
            self._draw_highlighted_text(draw, text, keywords, alpha)

        result_rgb = np.array(overlay.convert("RGB"))
        return result_rgb[..., ::-1]

    def get_active_subtitle(
        self, segments: list[dict], current_time: float
    ) -> Optional[dict]:
        """
        根据当前时间获取应显示的字幕段（含 words）。

        Returns:
            字幕段 dict（含 text 和 words），或 None
        """
        for seg in segments:
            if seg["start"] <= current_time <= seg["end"]:
                return seg
        return None

    # ── KTV 逐字渲染 ─────────────────────────────────────────────────────

    def _draw_karaoke(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        words: list[dict],
        current_time: float,
        alpha: float,
    ):
        """KTV 逐字渲染：已说=白，当前=青色，未说=灰"""
        lines = self._wrap_text(text)
        total_h = sum(get_text_size(line, self.font)[1] for line in lines)
        total_h += (len(lines) - 1) * self.line_gap
        y = self.bar_y + (self.bar_height - total_h) // 2

        # 构建字符级颜色映射（text 中每个字符对应颜色）
        char_colors = self._build_char_colors(text, words, current_time)

        char_idx = 0
        for line in lines:
            line_w, line_h = get_text_size(line, self.font)
            x = (self.w - line_w) // 2

            # 按颜色分组渲染
            cur_x = x
            i = 0
            while i < len(line):
                abs_idx = char_idx + i
                color = char_colors.get(abs_idx, self.spoken_color)
                # 找连续同色的段
                j = i + 1
                while j < len(line) and char_colors.get(char_idx + j, self.spoken_color) == color:
                    j += 1
                chunk = line[i:j]

                # 当前词加青色辉光效果
                if color == self.highlight_color:
                    self._draw_glow(draw, cur_x, y, chunk, alpha)
                else:
                    fill = (*color, int(alpha * 255))
                    if isinstance(self.font, DualFont):
                        self.font.draw_text(draw, cur_x, y, chunk, fill=fill)
                    else:
                        draw.text((cur_x, y), chunk, font=self.font, fill=fill)

                w_chunk, _ = get_text_size(chunk, self.font)
                cur_x += w_chunk
                i = j

            y += line_h + self.line_gap
            char_idx += len(line)

    def _build_char_colors(
        self,
        text: str,
        words: list[dict],
        current_time: float,
    ) -> dict:
        """
        为 text 中每个字符分配颜色。
        通过将 words 的词文本对齐到 text 中的位置来确定每个字符的状态。
        """
        char_colors: dict[int, tuple] = {}

        # 在 text 中顺序匹配每个 word
        search_start = 0
        for w in words:
            word_text = w["word"]
            idx = text.find(word_text, search_start)
            if idx == -1:
                # 尝试去空格匹配
                word_stripped = word_text.strip()
                idx = text.find(word_stripped, search_start)
                if idx == -1:
                    continue
                word_text = word_stripped

            # 判断词的状态
            w_start, w_end = w["start"], w["end"]
            if current_time >= w_end:
                color = self.spoken_color        # 已说完
            elif current_time >= w_start:
                color = self.highlight_color     # 正在说
            else:
                color = self.upcoming_color      # 未到

            for k in range(len(word_text)):
                char_colors[idx + k] = color

            search_start = idx + len(word_text)

        # 未匹配到词的字符默认白色
        for i in range(len(text)):
            if i not in char_colors:
                char_colors[i] = self.spoken_color

        return char_colors

    def _draw_glow(
        self,
        draw: ImageDraw.ImageDraw,
        x: int,
        y: int,
        text: str,
        alpha: float,
    ):
        """当前词：先画模糊辉光层再画清晰文字，实现发光效果"""
        # 辉光层：在单独图层上画文字再模糊
        glow_layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        glow_draw  = ImageDraw.Draw(glow_layer)
        glow_fill  = (*self.highlight_color, int(alpha * 180))
        if isinstance(self.font, DualFont):
            self.font.draw_text(glow_draw, x, y, text, fill=glow_fill)
        else:
            glow_draw.text((x, y), text, font=self.font, fill=glow_fill)

        # 高斯模糊
        glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=3))

        # 合到 draw 所在图层（通过 draw._image 访问底层图像）
        try:
            base = draw._image
            base.alpha_composite(glow_layer)
        except Exception:
            pass  # 无法访问底层时跳过辉光

        # 清晰文字
        fill = (*self.highlight_color, int(alpha * 255))
        if isinstance(self.font, DualFont):
            self.font.draw_text(draw, x, y, text, fill=fill)
        else:
            draw.text((x, y), text, font=self.font, fill=fill)

    # ── 关键词高亮渲染（非 KTV 模式） ────────────────────────────────────

    def _draw_highlighted_text(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        keywords: list[str],
        alpha: float = 1.0,
    ):
        """居中绘制文字，关键词青色高亮"""
        lines = self._wrap_text(text)
        total_h = sum(get_text_size(line, self.font)[1] for line in lines)
        total_h += (len(lines) - 1) * self.line_gap
        y = self.bar_y + (self.bar_height - total_h) // 2

        for line in lines:
            line_w, line_h = get_text_size(line, self.font)
            x = (self.w - line_w) // 2
            self._draw_line_with_highlight(draw, line, x, y, keywords, alpha)
            y += line_h + self.line_gap

    def _draw_line_with_highlight(
        self,
        draw: ImageDraw.ImageDraw,
        line: str,
        x: int,
        y: int,
        keywords: list[str],
        alpha: float = 1.0,
    ):
        if not keywords:
            fill = (*self.font_color, int(alpha * 255))
            if isinstance(self.font, DualFont):
                self.font.draw_text(draw, x, y, line, fill=fill)
            else:
                draw.text((x, y), line, font=self.font, fill=fill)
            return

        highlight_ranges = set()
        for kw in keywords:
            for m in re.finditer(re.escape(kw), line):
                for i in range(m.start(), m.end()):
                    highlight_ranges.add(i)

        cur_x = x
        i = 0
        while i < len(line):
            is_hl = i in highlight_ranges
            j = i
            while j < len(line) and (j in highlight_ranges) == is_hl:
                j += 1
            chunk = line[i:j]
            color = self.highlight_color if is_hl else self.font_color
            fill  = (*color, int(alpha * 255))
            if isinstance(self.font, DualFont):
                self.font.draw_text(draw, cur_x, y, chunk, fill=fill)
            else:
                draw.text((cur_x, y), chunk, font=self.font, fill=fill)
            chunk_w, _ = get_text_size(chunk, self.font)
            cur_x += chunk_w
            i = j

    # ── 工具 ─────────────────────────────────────────────────────────────

    def _wrap_text(self, text: str) -> list[str]:
        if len(text) <= self.max_chars:
            return [text]
        lines = []
        while len(text) > self.max_chars:
            lines.append(text[: self.max_chars])
            text = text[self.max_chars:]
        if text:
            lines.append(text)
        return lines
