"""
信息卡渲染模块 v4
- 5种卡片样式：list / quote / stats / highlight / steps
- 主题自适应配色（7种预设）
- 多卡累积列表（序号①②③），空间不足自动溢出对侧
- 进场动画：fade / slide / pop（需外部传入 x_offset / y_offset）
"""
import re
import numpy as np
from PIL import Image, ImageDraw
from typing import Union, Optional

from src.utils.font_helper import get_font, get_text_size, DualFont
from .card_data import InfoCard, TitleCard
from .template_registry import load_card_templates


# ── 主题配色预设 ─────────────────────────────────────────────────────────────
THEME_STYLES = {
    "tech": {
        "bg":      (10, 14, 26),
        "border":  (0, 140, 255),
        "title":   (190, 225, 255),
        "sub":     (120, 170, 220),
        "label":   (0, 140, 255),
        "num":     (0, 140, 255),
        "item":    (160, 200, 240),
        "dot":     (0, 140, 255),
        "accent":  (0, 140, 255),
    },
    "tutorial": {
        "bg":      (12, 22, 14),
        "border":  (0, 200, 90),
        "title":   (210, 255, 215),
        "sub":     (140, 210, 150),
        "label":   (0, 200, 90),
        "num":     (0, 200, 90),
        "item":    (170, 230, 180),
        "dot":     (0, 200, 90),
        "accent":  (0, 200, 90),
    },
    "inspirational": {
        "bg":      (24, 14, 4),
        "border":  (255, 155, 0),
        "title":   (255, 240, 195),
        "sub":     (220, 180, 100),
        "label":   (255, 155, 0),
        "num":     (255, 155, 0),
        "item":    (240, 210, 150),
        "dot":     (255, 155, 0),
        "accent":  (255, 155, 0),
    },
    "emotional": {
        "bg":      (20, 14, 26),
        "border":  (175, 95, 255),
        "title":   (238, 218, 255),
        "sub":     (180, 145, 220),
        "label":   (175, 95, 255),
        "num":     (175, 95, 255),
        "item":    (210, 180, 245),
        "dot":     (175, 95, 255),
        "accent":  (175, 95, 255),
    },
    "celebration": {
        "bg":      (26, 10, 18),
        "border":  (255, 75, 140),
        "title":   (255, 228, 238),
        "sub":     (220, 155, 185),
        "label":   (255, 75, 140),
        "num":     (255, 75, 140),
        "item":    (245, 190, 215),
        "dot":     (255, 75, 140),
        "accent":  (255, 75, 140),
    },
    "business": {
        "bg":      (14, 16, 20),
        "border":  (80, 110, 160),
        "title":   (230, 235, 245),
        "sub":     (160, 175, 200),
        "label":   (100, 140, 200),
        "num":     (100, 140, 200),
        "item":    (190, 205, 225),
        "dot":     (100, 140, 200),
        "accent":  (100, 140, 200),
    },
    "default": {
        "bg":      (18, 18, 28),
        "border":  (60, 60, 90),
        "title":   (255, 255, 255),
        "sub":     (180, 180, 200),
        "label":   (0, 212, 255),
        "num":     (0, 212, 255),
        "item":    (200, 200, 215),
        "dot":     (0, 212, 255),
        "accent":  (0, 212, 255),
    },
}

_LIST_NUMS = ["①","②","③","④","⑤","⑥","⑦","⑧","⑨","⑩",
              "⑪","⑫","⑬","⑭","⑮","⑯","⑰","⑱","⑲","⑳"]


def _draw(draw, xy, text, font, fill):
    if isinstance(font, DualFont):
        font.draw_text(draw, xy[0], xy[1], text, fill=fill)
    else:
        draw.text(xy, text, font=font, fill=fill)


class InfoCardRenderer:

    def __init__(self, config: dict, video_width: int, video_height: int):
        self.w = video_width
        self.h = video_height
        c = config.get("infocard", {})
        t = config.get("title_card", {})

        self.card_w     = int(self.w * c.get("width_ratio", 0.36))
        self.margin     = c.get("margin", 28)
        self.card_gap   = c.get("card_gap", 8)
        self.top_offset = c.get("top_offset", 80)
        self.px         = c.get("padding_x", 24)
        self.py         = c.get("padding_y", 18)
        self.radius     = c.get("border_radius", 12)
        self.bg_alpha   = c.get("bg_alpha", 0.90)
        self.border_w   = c.get("border_width", 1)

        self.font_title = get_font(c.get("title_font_size", 30))
        self.font_item  = get_font(c.get("subtitle_font_size", 20))
        self.font_label = get_font(c.get("label_font_size", 16))
        self.font_num   = get_font(c.get("list_number_font_size", 28))
        self.font_stat  = get_font(72)   # stats 样式大数字
        self.font_quote = get_font(26)   # quote 样式引言正文
        self.font_deco  = get_font(52)   # quote 装饰引号

        self.font_big       = get_font(t.get("big_font_size", 64))
        self.font_big_label = get_font(t.get("label_font_size", 14))
        self.font_big_desc  = get_font(t.get("desc_font_size", 18))
        self.cfg_title      = t

        self.max_h = int(self.h * 0.82) - self.top_offset

        # 品牌自定义色（可被外部覆盖）
        self.brand_color: Optional[tuple] = None
        self.templates = load_card_templates()

    def _style(self, theme: str) -> dict:
        s = dict(THEME_STYLES.get(theme, THEME_STYLES["default"]))
        if self.brand_color:
            for key in ("border", "label", "num", "dot", "accent"):
                s[key] = self.brand_color
        return s

    def _template(self, card: InfoCard) -> dict:
        name = (getattr(card, "template", "") or "").strip()
        if not name:
            return {}
        return dict(self.templates.get(name, {}))

    def _metrics(self, card: InfoCard) -> dict:
        style = getattr(card, "style", "list")
        template = self._template(card)
        surface = template.get("surface", {})
        spacing = template.get("spacing", {})
        quote = template.get("quote", {})
        highlight = template.get("highlight", {})
        steps = template.get("steps", {})
        card_list = template.get("list", {})
        badge = template.get("trigger_badge", {})

        return {
            "padding_x": int(spacing.get("padding_x", self.px)),
            "padding_y": int(spacing.get("padding_y", self.py)),
            "label_gap": int(spacing.get("label_gap", 6)),
            "title_gap": int(spacing.get("title_gap", 8)),
            "item_gap": int(spacing.get("item_gap", 4)),
            "radius": int(surface.get("radius", self.radius)),
            "border_width": int(surface.get("border_width", self.border_w)),
            "bg_alpha": float(surface.get("alpha", self.bg_alpha)),
            "quote_bar_width": int(quote.get("accent_bar_width", 5)),
            "quote_separator_alpha": int(quote.get("separator_alpha", 100)),
            "highlight_bar_width": int(highlight.get("accent_bar_width", 8)),
            "steps_connector_width": int(steps.get("connector_width", 2)),
            "list_number_gap": int(card_list.get("title_number_gap", 8)),
            "badge_alpha": int(badge.get("alpha", 220)),
            "badge_prefix": str(badge.get("prefix", "▶ ")),
            "style_override": str(template.get("style", style) or style),
        }

    # ── 单张卡 / TitleCard ─────────────────────────────────────────────────

    def render_frame(self, frame, cards, face_side="right",
                     alphas=None, gesture_offset=0,
                     x_offsets=None, y_offsets=None):
        if not cards:
            return frame
        pil = Image.fromarray(frame[..., ::-1]).convert("RGBA")
        for card in cards:
            side  = card.side or ("left" if face_side == "right" else "right")
            alpha = (alphas or {}).get(id(card), 1.0)
            if alpha <= 0.01:
                continue
            xo = (x_offsets or {}).get(id(card), 0)
            yo = (y_offsets or {}).get(id(card), 0)
            if isinstance(card, TitleCard):
                pil = self._render_title(pil, card, side, alpha,
                                         gesture_offset + yo, xo)
            else:
                pil = self._render_single(pil, card, side, alpha,
                                          gesture_offset + yo, xo)
        return np.array(pil.convert("RGB"))[..., ::-1]

    # ── 多卡累积列表（主入口）─────────────────────────────────────────────

    def render_frame_multi(self, frame, info_cards, face_side="right",
                           alphas=None, gesture_offset=0, card_sides=None,
                           x_offsets=None, y_offsets=None):
        """
        累积列表渲染：同侧垂直堆叠，超出可用高度时自动溢出到对侧。
        每张卡独立使用 card_sides 里的侧位，不强制跟随第一张。
        只有同时活跃 2 张及以上卡片时才显示 ①②③ 序号。
        """
        if not info_cards:
            return frame

        show_nums = len(info_cards) >= 2

        # 确定主侧（第一张卡的侧位）
        first = info_cards[0]
        if card_sides and id(first) in card_sides:
            primary = card_sides[id(first)]
        else:
            primary = first.side or ("left" if face_side == "right" else "right")
        overflow = "right" if primary == "left" else "left"

        pil = Image.fromarray(frame[..., ::-1]).convert("RGBA")

        y_primary  = self.top_offset + gesture_offset
        y_overflow = self.top_offset + gesture_offset

        for i, card in enumerate(info_cards):
            alpha = (alphas or {}).get(id(card), 1.0)
            card_h = self._card_height(card)
            num = (_LIST_NUMS[i] if i < len(_LIST_NUMS) else f"{i+1}.") if show_nums else ""

            if card_sides is not None and id(card) in card_sides:
                side = card_sides[id(card)]
            else:
                used = y_primary - self.top_offset
                side = primary if used + card_h <= self.max_h else overflow
                if card_sides is not None:
                    card_sides[id(card)] = side

            xo = (x_offsets or {}).get(id(card), 0)
            yo = (y_offsets or {}).get(id(card), 0)

            if side == primary:
                y = y_primary + yo
                y_primary += card_h + self.card_gap
            else:
                y = y_overflow + yo
                y_overflow += card_h + self.card_gap

            if alpha > 0.01:
                pil = self._draw_card(pil, card, side, y, card_h, alpha, num, xo)

        return np.array(pil.convert("RGB"))[..., ::-1]

    # ── 内部：计算卡片高度 ───────────────────────────────────────────────

    def _card_height(self, card: InfoCard) -> int:
        m = self._metrics(card)
        style = m["style_override"]
        h = m["padding_y"] * 2

        if style == "quote":
            # 装饰引号行 + 引言正文 + 分隔线 + 来源
            _, qh = get_text_size("❝", self.font_deco)
            h += qh + 4
            lines = self._wrap(card.title or "", self.card_w - m["padding_x"] * 2 - 8, self.font_quote)
            for ln in lines:
                _, lh = get_text_size(ln or "A", self.font_quote)
                h += lh + 4
            if card.subtitle:
                _, sh = get_text_size(card.subtitle, self.font_item)
                h += sh + 12
            return h

        if style == "stats":
            if card.label:
                _, lh = get_text_size(card.label, self.font_label)
                h += lh + m["label_gap"]
            _, th = get_text_size(card.title or "A", self.font_item)
            h += th + m["title_gap"]
            stat_text = card.items[0] if card.items else ""
            _, sh = get_text_size(stat_text or "0", self.font_stat)
            h += sh + m["title_gap"]
            for item in card.items[1:]:
                _, ih = get_text_size(item or "A", self.font_item)
                h += ih + m["item_gap"]
            return h

        if style == "highlight":
            if card.label:
                _, lh = get_text_size(card.label, self.font_label)
                h += lh + m["label_gap"]
            _, th = get_text_size(card.title or "A", self.font_title)
            h += th + m["title_gap"]
            for item in (card.items or []):
                _, ih = get_text_size(item or "A", self.font_item)
                h += ih + m["item_gap"]
            if card.subtitle and not card.items:
                _, sh = get_text_size(card.subtitle, self.font_item)
                h += sh + m["item_gap"]
            return h

        if style == "steps":
            if card.title:
                _, th = get_text_size(card.title, self.font_label)
                h += th + m["title_gap"]
            for item in (card.items or []):
                _, nh = get_text_size("①", self.font_num)
                _, ih = get_text_size(item or "A", self.font_item)
                h += max(nh, ih) + m["item_gap"] + 4
            return h

        # default: list
        if card.label:
            _, lh = get_text_size(card.label, self.font_label)
            h += lh + m["label_gap"]
        _, nh = get_text_size("①", self.font_num)
        _, th = get_text_size(card.title or "A", self.font_title)
        h += max(nh, th) + m["title_gap"] // 2
        for item in (card.items or []):
            _, ih = get_text_size(item or "A", self.font_item)
            h += ih + m["item_gap"]
        if card.subtitle and not card.items:
            _, sh = get_text_size(card.subtitle, self.font_item)
            h += sh + m["title_gap"]
        return h

    # ── 内部：单张卡渲染（非列表模式）───────────────────────────────────

    def _render_single(self, pil, card, side, alpha, gesture_offset, x_offset=0):
        h = self._card_height(card)
        return self._draw_card(pil, card, side,
                               self.top_offset + gesture_offset, h, alpha,
                               list_num="", x_offset=x_offset)

    # ── 核心绘制：按 style 分支 ──────────────────────────────────────────

    def _draw_card(self, pil, card: InfoCard, side: str, y: int,
                   card_h: int, alpha: float,
                   list_num: str = "", x_offset: int = 0) -> Image.Image:
        style = self._metrics(card)["style_override"]

        if style == "quote":
            pil = self._draw_quote(pil, card, side, y, card_h, alpha, x_offset)
        elif style == "stats":
            pil = self._draw_stats(pil, card, side, y, card_h, alpha, x_offset)
        elif style == "highlight":
            pil = self._draw_highlight(pil, card, side, y, card_h, alpha, x_offset)
        elif style == "steps":
            pil = self._draw_steps(pil, card, side, y, card_h, alpha, x_offset)
        else:
            pil = self._draw_list(pil, card, side, y, card_h, alpha, list_num, x_offset)

        # 触发卡：右上角关键词角标
        if getattr(card, "layer", "structure") == "trigger":
            kw = getattr(card, "trigger_keyword", "") or card.title[:6]
            if kw:
                pil = self._draw_trigger_badge(pil, card, side, y, card_h,
                                               alpha, kw, x_offset)
        return pil

    def _draw_trigger_badge(self, pil, card, side, y, card_h,
                            alpha, keyword, x_offset=0) -> Image.Image:
        """在触发卡右上角绘制关键词角标（彩色小胶囊）"""
        s   = self._style(card.theme)
        m   = self._metrics(card)
        cx  = self._card_x(side) + x_offset  # 卡片左边缘 x

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        # 计算角标文字和尺寸
        badge_text = f"{m['badge_prefix']}{keyword}"
        bw, bh = get_text_size(badge_text, self.font_label)
        bpad_x, bpad_y = 8, 4
        badge_w = bw + bpad_x * 2
        badge_h = bh + bpad_y * 2

        # 角标位置：卡片右上角外侧（贴着卡片顶部右边缘）
        badge_x = cx + self.card_w - badge_w - 6
        badge_y = y - badge_h // 2

        # 胶囊背景
        draw.rounded_rectangle(
            [badge_x, badge_y, badge_x + badge_w, badge_y + badge_h],
            radius=badge_h // 2,
            fill=(*s["accent"], int(m["badge_alpha"] * alpha)),
        )
        # 角标文字（白色）
        _draw(draw, (badge_x + bpad_x, badge_y + bpad_y),
              badge_text, self.font_label,
              (255, 255, 255, int(255 * alpha)))

        return Image.alpha_composite(pil, layer)

    def _bg_alpha(self, card, alpha: float) -> int:
        """触发卡背景略透明（0.80），结构卡正常（0.90）"""
        ratio = self._metrics(card)["bg_alpha"]
        if getattr(card, "layer", "structure") == "trigger":
            ratio = min(ratio, 0.80)
        return int(ratio * alpha * 255)

    # ── 样式 1：list（默认要点列表）──────────────────────────────────────

    def _draw_list(self, pil, card, side, y, card_h, alpha,
                   list_num="", x_offset=0):
        s  = self._style(card.theme)
        m  = self._metrics(card)
        x  = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        draw.rounded_rectangle(rect, radius=m["radius"], fill=(*s["bg"], ba))
        if m["border_width"] > 0:
            draw.rounded_rectangle(rect, radius=m["radius"],
                                   outline=(*s["border"], int(230 * alpha)),
                                   width=m["border_width"])

        tx = x + m["padding_x"]
        ty = y + m["padding_y"]

        if card.label:
            _draw(draw, (tx, ty), card.label, self.font_label,
                  (*s["label"], int(255 * alpha)))
            _, lh = get_text_size(card.label, self.font_label)
            ty += lh + m["label_gap"]

        nw = 0
        if list_num:
            _draw(draw, (tx, ty), list_num, self.font_num,
                  (*s["num"], int(255 * alpha)))
            nw, nh = get_text_size(list_num, self.font_num)
            nw += m["list_number_gap"]
        else:
            nh = 0

        _, th = get_text_size(card.title or "", self.font_title)
        title_y = ty + max(0, (nh - th) // 2)
        self._draw_hl(draw, card.title or "", tx + nw, title_y,
                      self.font_title, s["title"], card.highlight_words, s["num"])
        ty += max(nh, th) + m["title_gap"] // 2

        if card.items:
            for item in card.items:
                dot_x = tx + nw
                _draw(draw, (dot_x, ty), "· ", self.font_item,
                      (*s["dot"], int(220 * alpha)))
                dw, _ = get_text_size("· ", self.font_item)
                self._draw_hl(draw, item, dot_x + dw, ty,
                              self.font_item, s["item"],
                              card.highlight_words, s["num"])
                _, ih = get_text_size(item or "A", self.font_item)
                ty += ih + m["item_gap"]
        elif card.subtitle:
            _draw(draw, (tx + nw, ty), card.subtitle, self.font_item,
                  (*s["sub"], int(220 * alpha)))

        return Image.alpha_composite(pil, layer)

    # ── 样式 2：quote（引言/金句卡）──────────────────────────────────────

    def _draw_quote(self, pil, card, side, y, card_h, alpha, x_offset=0):
        s  = self._style(card.theme)
        m  = self._metrics(card)
        x  = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        draw.rounded_rectangle(rect, radius=m["radius"], fill=(*s["bg"], ba))
        # 左侧粗竖线装饰
        bar_x = x + 1 if m["border_width"] > 0 else x
        draw.rectangle([bar_x, y + 6, bar_x + m["quote_bar_width"], y + card_h - 6],
                       fill=(*s["accent"], int(230 * alpha)))

        tx = x + m["padding_x"] + 8
        ty = y + m["padding_y"]

        # 装饰引号
        _draw(draw, (tx, ty), "❝", self.font_deco,
              (*s["accent"], int(180 * alpha)))
        _, qh = get_text_size("❝", self.font_deco)
        ty += qh + 4

        # 引言正文（自动换行）
        lines = self._wrap(card.title or "", self.card_w - m["padding_x"] * 2 - 8, self.font_quote)
        for ln in lines:
            self._draw_hl(draw, ln, tx, ty, self.font_quote,
                          s["title"], card.highlight_words, s["accent"])
            _, lh = get_text_size(ln or "A", self.font_quote)
            ty += lh + 4

        # 分隔线 + 来源
        if card.subtitle:
            ty += 8
            draw.line([tx, ty, x + self.card_w - m["padding_x"], ty],
                      fill=(*s["accent"], int(m["quote_separator_alpha"] * alpha)), width=1)
            ty += 8
            _draw(draw, (tx, ty), f"— {card.subtitle}", self.font_item,
                  (*s["sub"], int(200 * alpha)))

        return Image.alpha_composite(pil, layer)

    # ── 样式 3：stats（数据卡）───────────────────────────────────────────

    def _draw_stats(self, pil, card, side, y, card_h, alpha, x_offset=0):
        s  = self._style(card.theme)
        m  = self._metrics(card)
        x  = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        draw.rounded_rectangle(rect, radius=m["radius"], fill=(*s["bg"], ba))
        if m["border_width"] > 0:
            draw.rounded_rectangle(rect, radius=m["radius"],
                                   outline=(*s["accent"], int(230 * alpha)),
                                   width=m["border_width"])

        tx = x + m["padding_x"]
        ty = y + m["padding_y"]

        # 标签
        if card.label:
            _draw(draw, (tx, ty), card.label, self.font_label,
                  (*s["label"], int(255 * alpha)))
            _, lh = get_text_size(card.label, self.font_label)
            ty += lh + m["label_gap"]

        # 指标名称（小字）
        if card.title:
            _draw(draw, (tx, ty), card.title, self.font_item,
                  (*s["sub"], int(200 * alpha)))
            _, th = get_text_size(card.title, self.font_item)
            ty += th + m["title_gap"]

        # 主数据（超大字，居中）
        stat_text = card.items[0] if card.items else ""
        if stat_text:
            sw, sh = get_text_size(stat_text, self.font_stat)
            stat_x = x + (self.card_w - sw) // 2
            _draw(draw, (stat_x, ty), stat_text, self.font_stat,
                  (*s["accent"], int(255 * alpha)))
            ty += sh + m["title_gap"]

        # 补充说明（items[1:]）
        for item in (card.items[1:] if card.items else []):
            iw, ih = get_text_size(item or "A", self.font_item)
            item_x = x + (self.card_w - iw) // 2
            _draw(draw, (item_x, ty), item, self.font_item,
                  (*s["item"], int(180 * alpha)))
            ty += ih + m["item_gap"]

        return Image.alpha_composite(pil, layer)

    # ── 样式 4：highlight（重点提示卡）──────────────────────────────────

    def _draw_highlight(self, pil, card, side, y, card_h, alpha, x_offset=0):
        s  = self._style(card.theme)
        m  = self._metrics(card)
        x  = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        draw.rounded_rectangle(rect, radius=m["radius"], fill=(*s["bg"], ba))
        # 粗左边框（8px 强调）
        draw.rectangle([x, y + m["radius"], x + m["highlight_bar_width"], y + card_h - m["radius"]],
                       fill=(*s["accent"], int(255 * alpha)))
        draw.rectangle([x, y + m["radius"] // 2, x + m["highlight_bar_width"], y + card_h - m["radius"] // 2],
                       fill=(*s["accent"], int(255 * alpha)))

        tx = x + m["padding_x"] + m["highlight_bar_width"]
        ty = y + m["padding_y"]

        if card.label:
            _draw(draw, (tx, ty), card.label, self.font_label,
                  (*s["accent"], int(255 * alpha)))
            _, lh = get_text_size(card.label, self.font_label)
            ty += lh + m["label_gap"]

        self._draw_hl(draw, card.title or "", tx, ty,
                      self.font_title, s["title"], card.highlight_words, s["accent"])
        _, th = get_text_size(card.title or "A", self.font_title)
        ty += th + m["title_gap"]

        # 要点（无项目符号，干净排列）
        if card.items:
            for item in card.items:
                self._draw_hl(draw, item, tx, ty,
                              self.font_item, s["item"],
                              card.highlight_words, s["accent"])
                _, ih = get_text_size(item or "A", self.font_item)
                ty += ih + m["item_gap"]
        elif card.subtitle:
            _draw(draw, (tx, ty), card.subtitle, self.font_item,
                  (*s["sub"], int(200 * alpha)))

        return Image.alpha_composite(pil, layer)

    # ── 样式 5：steps（步骤卡）──────────────────────────────────────────

    def _draw_steps(self, pil, card, side, y, card_h, alpha, x_offset=0):
        s  = self._style(card.theme)
        m  = self._metrics(card)
        x  = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        draw.rounded_rectangle(rect, radius=m["radius"], fill=(*s["bg"], ba))
        if m["border_width"] > 0:
            draw.rounded_rectangle(rect, radius=m["radius"],
                                   outline=(*s["border"], int(230 * alpha)),
                                   width=m["border_width"])

        tx = x + m["padding_x"]
        ty = y + m["padding_y"]

        # 可选标题行
        if card.title:
            _draw(draw, (tx, ty), card.title, self.font_label,
                  (*s["sub"], int(200 * alpha)))
            _, th = get_text_size(card.title, self.font_label)
            ty += th + m["title_gap"]

        items = card.items or []
        step_nums = ["①","②","③","④","⑤","⑥","⑦","⑧","⑨","⑩"]
        _, num_h  = get_text_size("①", self.font_num)
        _, item_h = get_text_size("A", self.font_item)
        row_h     = max(num_h, item_h) + m["item_gap"] + 4

        for i, item in enumerate(items):
            num_str = step_nums[i] if i < len(step_nums) else f"{i+1}."
            # 圆形序号背景
            nr = num_h // 2 + 2
            cx = tx + nr
            cy = ty + row_h // 2
            draw.ellipse([cx - nr, cy - nr, cx + nr, cy + nr],
                         fill=(*s["accent"], int(200 * alpha)))
            # 序号文字（白色）
            nw, _ = get_text_size(num_str, self.font_num)
            _draw(draw, (cx - nw // 2, cy - num_h // 2), num_str,
                  self.font_num, (255, 255, 255, int(255 * alpha)))
            # 步骤文字
            text_x = tx + nr * 2 + 10
            self._draw_hl(draw, item, text_x, ty + (row_h - item_h) // 2,
                          self.font_item, s["item"],
                          card.highlight_words, s["accent"])
            # 连接线（除最后一步）
            if i < len(items) - 1:
                line_x = cx
                draw.line([line_x, cy + nr, line_x, cy + row_h - nr + 4],
                          fill=(*s["accent"], int(120 * alpha)), width=m["steps_connector_width"])
            ty += row_h

        return Image.alpha_composite(pil, layer)

    # ── 大标题卡 ─────────────────────────────────────────────────────────

    def _render_title(self, pil, card: TitleCard, side, alpha,
                      gesture_offset, x_offset=0):
        t = self.cfg_title
        s = self._style(card.theme)
        x = (self.w // 2 if side == "right" else t.get("left_margin", 24)) + x_offset
        y = t.get("top_margin", 60) + gesture_offset

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)
        ta    = int(255 * alpha)

        if card.label:
            _draw(draw, (x, y), card.label, self.font_big_label,
                  (*s["label"], ta))
            _, lh = get_text_size(card.label, self.font_big_label)
            y += lh + 8

        for line in card.big_title.split("\n"):
            self._draw_hl(draw, line, x, y, self.font_big,
                          s["title"], card.highlight_words, s["num"])
            _, lh = get_text_size(line or "A", self.font_big)
            y += lh + 4

        if card.description:
            y += 12
            _draw(draw, (x, y), card.description, self.font_big_desc,
                  (*s["sub"], ta))

        return Image.alpha_composite(pil, layer)

    # ── 工具方法 ─────────────────────────────────────────────────────────

    def _card_x(self, side: str) -> int:
        return (self.w - self.margin - self.card_w) if side == "right" else self.margin

    def _wrap(self, text: str, max_width: int, font) -> list[str]:
        """简单按字符数换行（CJK 每字约等宽）"""
        if not text:
            return [""]
        lines = []
        current = ""
        for ch in text:
            test = current + ch
            w, _ = get_text_size(test, font)
            if w > max_width and current:
                lines.append(current)
                current = ch
            else:
                current = test
        if current:
            lines.append(current)
        return lines or [""]

    def _draw_hl(self, draw, text, x, y, font, base_color,
                 keywords, hl_color):
        if not keywords:
            _draw(draw, (x, y), text, font, (*base_color, 255))
            return
        hl = set()
        for kw in (keywords or []):
            for m in re.finditer(re.escape(kw), text):
                hl.update(range(m.start(), m.end()))
        cx, i = x, 0
        while i < len(text):
            is_h = i in hl
            j    = i
            while j < len(text) and (j in hl) == is_h:
                j += 1
            chunk = text[i:j]
            col   = hl_color if is_h else base_color
            _draw(draw, (cx, y), chunk, font, (*col, 255))
            cw, _ = get_text_size(chunk, font)
            cx += cw
            i   = j
