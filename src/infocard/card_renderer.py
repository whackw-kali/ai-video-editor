"""
信息卡渲染模块
- 小信息卡（InfoCard）：深色圆角矩形，白色标题 + 灰色描述，支持青色标签/高亮词
- 大标题卡（TitleCard）：左/右侧超大标题，参考截图1/3风格
- 支持多张小卡叠放
- 位置由外部（人脸检测）决定 side="left"/"right"
"""
import re
import numpy as np
from PIL import Image, ImageDraw
from typing import Union

from src.utils.font_helper import get_font, get_text_size, DualFont
from .card_data import InfoCard, TitleCard


def _draw(draw: ImageDraw.ImageDraw, xy: tuple, text: str, font, fill: tuple):
    """兼容 DualFont 和普通 PIL 字体的绘制函数"""
    if isinstance(font, DualFont):
        font.draw_text(draw, xy[0], xy[1], text, fill=fill)
    else:
        draw.text(xy, text, font=font, fill=fill)


class InfoCardRenderer:
    """将信息卡渲染到视频帧上"""

    def __init__(self, config: dict, video_width: int, video_height: int):
        self.w = video_width
        self.h = video_height
        self.cfg_card = config.get("infocard", {})
        self.cfg_title = config.get("title_card", {})

        # 小卡配置
        c = self.cfg_card
        self.card_w = int(self.w * c.get("width_ratio", 0.30))
        self.margin = c.get("margin", 24)
        self.card_gap = c.get("card_gap", 12)
        self.top_offset = c.get("top_offset", 80)
        self.px = c.get("padding_x", 20)
        self.py = c.get("padding_y", 16)
        self.radius = c.get("border_radius", 10)
        self.bg_color = tuple(c.get("bg_color", [18, 18, 28]))
        self.bg_alpha = c.get("bg_alpha", 0.88)
        self.border_color = tuple(c.get("border_color", [50, 50, 70]))
        self.border_w = c.get("border_width", 1)
        self.title_color = tuple(c.get("title_color", [255, 255, 255]))
        self.subtitle_color = tuple(c.get("subtitle_color", [160, 160, 180]))
        self.label_color = tuple(c.get("label_color", [0, 212, 255]))
        self.highlight_color = tuple(c.get("title_highlight_color", [0, 212, 255]))

        # 字体
        self.font_title = get_font(c.get("title_font_size", 22))
        self.font_sub = get_font(c.get("subtitle_font_size", 14))
        self.font_label = get_font(c.get("label_font_size", 12))

        # 大标题卡字体
        t = self.cfg_title
        self.font_big = get_font(t.get("big_font_size", 64))
        self.font_big_label = get_font(t.get("label_font_size", 14))
        self.font_big_desc = get_font(t.get("desc_font_size", 16))

    # ---------------------------------------------------------------
    # 公共入口
    # ---------------------------------------------------------------

    def render_frame(
        self,
        frame: np.ndarray,
        cards: list[Union[InfoCard, TitleCard]],
        face_side: str = "right",
        alphas: dict = None,          # card id → alpha 系数（动画引擎提供）
        gesture_offset: int = 0,      # 手势检测时卡片垂直偏移量（像素）
    ) -> np.ndarray:
        """
        在 frame 上叠加所有当前有效的信息卡。
        face_side:      人脸所在侧（"left"/"right"），信息卡放对侧。
        alphas:         {id(card): alpha_float} 淡入淡出系数
        gesture_offset: 手势触发时整体上移的像素数
        """
        if not cards:
            return frame

        pil_img = Image.fromarray(frame[..., ::-1]).convert("RGBA")

        for card in cards:
            side = card.side
            if side is None:
                side = "left" if face_side == "right" else "right"

            alpha = (alphas or {}).get(id(card), 1.0)
            if alpha <= 0.01:
                continue

            if isinstance(card, TitleCard):
                pil_img = self._render_title_card(pil_img, card, side, alpha, gesture_offset)
            elif isinstance(card, InfoCard):
                pil_img = self._render_info_card_standalone(pil_img, card, side, alpha, gesture_offset)

        result_rgb = np.array(pil_img.convert("RGB"))
        return result_rgb[..., ::-1]

    def render_frame_multi(
        self,
        frame: np.ndarray,
        info_cards: list[InfoCard],
        face_side: str = "right",
        alphas: dict = None,
        gesture_offset: int = 0,
    ) -> np.ndarray:
        """多张小信息卡垂直堆叠（类似截图2）"""
        if not info_cards:
            return frame

        side = info_cards[0].side
        if side is None:
            side = "left" if face_side == "right" else "right"

        pil_img = Image.fromarray(frame[..., ::-1]).convert("RGBA")

        y_cursor = self.top_offset + gesture_offset
        for card in info_cards:
            alpha = (alphas or {}).get(id(card), 1.0)
            if alpha <= 0.01:
                y_cursor += self._calc_card_height(card) + self.card_gap
                continue
            card_h = self._calc_card_height(card)
            pil_img = self._draw_info_card(pil_img, card, side, y_cursor, card_h, alpha)
            y_cursor += card_h + self.card_gap

        result_rgb = np.array(pil_img.convert("RGB"))
        return result_rgb[..., ::-1]

    # ---------------------------------------------------------------
    # 小信息卡渲染
    # ---------------------------------------------------------------

    def _render_info_card_standalone(
        self, pil_img: Image.Image, card: InfoCard, side: str,
        alpha: float = 1.0, gesture_offset: int = 0
    ) -> Image.Image:
        card_h = self._calc_card_height(card)
        return self._draw_info_card(pil_img, card, side,
                                    self.top_offset + gesture_offset, card_h, alpha)

    def _calc_card_height(self, card: InfoCard) -> int:
        """计算卡片高度"""
        total = self.py * 2
        if card.label:
            _, lh = get_text_size(card.label, self.font_label)
            total += lh + 4
        _, th = get_text_size(card.title, self.font_title)
        total += th
        if card.subtitle:
            _, sh = get_text_size(card.subtitle, self.font_sub)
            total += sh + 6
        return total

    def _draw_info_card(
        self,
        pil_img: Image.Image,
        card: InfoCard,
        side: str,
        y: int,
        card_h: int,
        alpha: float = 1.0,
    ) -> Image.Image:
        """绘制单张小信息卡"""
        # 计算 x 位置
        if side == "right":
            x = self.w - self.margin - self.card_w
        else:
            x = self.margin

        base_alpha = int(self.bg_alpha * alpha * 255)
        card_layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(card_layer)

        # 背景圆角矩形
        rect = [x, y, x + self.card_w, y + card_h]
        draw.rounded_rectangle(rect, radius=self.radius, fill=(*self.bg_color, base_alpha))
        if self.border_w > 0:
            draw.rounded_rectangle(
                rect,
                radius=self.radius,
                outline=(*self.border_color, int(200 * alpha)),
                width=self.border_w,
            )

        # 文字内容
        text_x = x + self.px
        text_y = y + self.py

        if card.label:
            _draw(draw, (text_x, text_y), card.label, self.font_label, (*self.label_color, 255))
            _, lh = get_text_size(card.label, self.font_label)
            text_y += lh + 4

        # 标题（含高亮）
        self._draw_highlighted(
            draw, card.title, text_x, text_y,
            self.font_title, self.title_color, card.highlight_words
        )
        _, th = get_text_size(card.title, self.font_title)
        text_y += th

        if card.subtitle:
            text_y += 6
            _draw(draw, (text_x, text_y), card.subtitle, self.font_sub, (*self.subtitle_color, 255))

        return Image.alpha_composite(pil_img, card_layer)

    # ---------------------------------------------------------------
    # 大标题卡渲染（截图1/3风格）
    # ---------------------------------------------------------------

    def _render_title_card(
        self, pil_img: Image.Image, card: TitleCard, side: str,
        alpha: float = 1.0, gesture_offset: int = 0
    ) -> Image.Image:
        t = self.cfg_title
        left_margin = t.get("left_margin", 24)
        top_margin = t.get("top_margin", 60) + gesture_offset
        big_title_color = tuple(t.get("big_title_color", [255, 255, 255]))
        big_highlight = tuple(t.get("big_highlight_color", [0, 212, 255]))
        label_color = tuple(t.get("label_color", [0, 212, 255]))
        desc_color = tuple(t.get("desc_color", [200, 200, 210]))

        if side == "right":
            x = self.w // 2
        else:
            x = left_margin

        card_layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(card_layer)

        y = top_margin

        text_alpha = int(255 * alpha)
        # 标签行
        if card.label:
            _draw(draw, (x, y), card.label, self.font_big_label, (*label_color, text_alpha))
            _, lh = get_text_size(card.label, self.font_big_label)
            y += lh + 8

        # 大标题（多行）
        for line in card.big_title.split("\n"):
            self._draw_highlighted(
                draw, line, x, y, self.font_big, big_title_color,
                card.highlight_words, highlight_color=big_highlight
            )
            _, lh = get_text_size(line if line else "A", self.font_big)
            y += lh + 4

        # 描述
        if card.description:
            y += 12
            _draw(draw, (x, y), card.description, self.font_big_desc, (*desc_color, text_alpha))

        return Image.alpha_composite(pil_img, card_layer)

    # ---------------------------------------------------------------
    # 工具
    # ---------------------------------------------------------------

    def _draw_highlighted(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        x: int,
        y: int,
        font,
        base_color: tuple,
        keywords: list[str],
        highlight_color: tuple = None,
    ):
        """绘制含高亮关键词的文字行（支持 DualFont 中英混排）"""
        hc = highlight_color or self.highlight_color

        if not keywords:
            _draw(draw, (x, y), text, font, (*base_color, 255))
            return

        highlight_ranges = set()
        for kw in keywords:
            for m in re.finditer(re.escape(kw), text):
                for i in range(m.start(), m.end()):
                    highlight_ranges.add(i)

        cur_x = x
        i = 0
        while i < len(text):
            is_hl = i in highlight_ranges
            j = i
            while j < len(text) and (j in highlight_ranges) == is_hl:
                j += 1
            chunk = text[i:j]
            color = hc if is_hl else base_color
            _draw(draw, (cur_x, y), chunk, font, (*color, 255))
            cw, _ = get_text_size(chunk, font)
            cur_x += cw
            i = j
