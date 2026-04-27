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
from src.utils.font_presets import load_font_presets
from .card_data import InfoCard, TitleCard
from .template_registry import load_card_templates


# ── 主题配色预设 ─────────────────────────────────────────────────────────────
THEME_STYLES = {
    "tech": {
        "bg":      (9, 16, 28),
        "border":  (76, 170, 255),
        "title":   (247, 250, 252),
        "sub":     (155, 171, 191),
        "label":   (95, 198, 240),
        "num":     (95, 198, 240),
        "item":    (217, 226, 236),
        "dot":     (95, 198, 240),
        "accent":  (76, 170, 255),
    },
    "tutorial": {
        "bg":      (13, 21, 18),
        "border":  (86, 196, 136),
        "title":   (247, 250, 248),
        "sub":     (159, 182, 170),
        "label":   (102, 205, 148),
        "num":     (102, 205, 148),
        "item":    (219, 229, 223),
        "dot":     (102, 205, 148),
        "accent":  (86, 196, 136),
    },
    "inspirational": {
        "bg":      (25, 17, 10),
        "border":  (227, 158, 77),
        "title":   (249, 245, 237),
        "sub":     (181, 165, 146),
        "label":   (238, 171, 84),
        "num":     (238, 171, 84),
        "item":    (231, 221, 207),
        "dot":     (238, 171, 84),
        "accent":  (227, 158, 77),
    },
    "emotional": {
        "bg":      (27, 15, 18),
        "border":  (224, 116, 124),
        "title":   (250, 244, 244),
        "sub":     (188, 162, 165),
        "label":   (235, 130, 138),
        "num":     (235, 130, 138),
        "item":    (229, 217, 219),
        "dot":     (235, 130, 138),
        "accent":  (224, 116, 124),
    },
    "celebration": {
        "bg":      (28, 12, 20),
        "border":  (255, 113, 147),
        "title":   (250, 242, 244),
        "sub":     (190, 164, 171),
        "label":   (255, 132, 162),
        "num":     (255, 132, 162),
        "item":    (232, 216, 220),
        "dot":     (255, 132, 162),
        "accent":  (255, 113, 147),
    },
    "business": {
        "bg":      (15, 18, 24),
        "border":  (92, 138, 204),
        "title":   (247, 249, 252),
        "sub":     (154, 167, 183),
        "label":   (125, 188, 226),
        "num":     (125, 188, 226),
        "item":    (217, 224, 232),
        "dot":     (125, 188, 226),
        "accent":  (92, 138, 204),
    },
    "knowledge": {
        "bg":      (8, 14, 16),
        "border":  (93, 128, 118),
        "title":   (247, 249, 245),
        "sub":     (160, 173, 166),
        "label":   (146, 217, 191),
        "num":     (146, 217, 191),
        "item":    (219, 226, 221),
        "dot":     (146, 217, 191),
        "accent":  (111, 203, 170),
    },
    "default": {
        "bg":      (18, 20, 28),
        "border":  (102, 122, 156),
        "title":   (247, 249, 252),
        "sub":     (160, 171, 188),
        "label":   (92, 183, 232),
        "num":     (92, 183, 232),
        "item":    (216, 223, 232),
        "dot":     (92, 183, 232),
        "accent":  (92, 183, 232),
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
        self.config = config
        c = config.get("infocard", {})
        t = config.get("title_card", {})
        self.adaptive_palette = config.get("adaptive_palette", {}) or {}

        self.card_w     = int(self.w * c.get("width_ratio", 0.36))
        self.margin     = c.get("margin", 28)
        self.card_gap   = max(18, c.get("card_gap", 8))
        self.top_offset = c.get("top_offset", 80)
        self.px         = c.get("padding_x", 24)
        self.py         = c.get("padding_y", 18)
        self.radius     = c.get("border_radius", 12)
        self.bg_alpha   = c.get("bg_alpha", 0.90)
        self.border_w   = c.get("border_width", 1)
        self.card_font_preset = c.get("font_preset", "default")
        self.title_font_preset = t.get("font_preset", self.card_font_preset)
        self.card_font_sizes = {
            "title": c.get("title_font_size", 30),
            "body": c.get("subtitle_font_size", 20),
            "label": c.get("label_font_size", 16),
            "number": c.get("list_number_font_size", 28),
            "stat": c.get("stat_font_size", 72),
            "quote": c.get("quote_font_size", 26),
            "deco": c.get("quote_deco_font_size", 52),
        }
        self.title_font_sizes = {
            "big_title": t.get("big_font_size", 64),
            "label": t.get("label_font_size", 14),
            "desc": t.get("desc_font_size", 18),
        }
        self.cfg_title      = t

        self.max_h = int(self.h * 0.82) - self.top_offset

        # 品牌自定义色（可被外部覆盖）
        self.brand_color: Optional[tuple] = None
        self.templates = load_card_templates()
        self.font_presets = load_font_presets()
        self._font_bundle_cache: dict[str, dict] = {}
        self._title_font_bundle_cache: dict[str, dict] = {}
        # 动画引擎（stagger_list / number_roll 等高级动效共用）
        # 延迟导入以避免 animation → infocard → card_renderer → animation 的循环依赖
        from src.utils.animation import AnimationEngine
        self._anim_engine = AnimationEngine(config)

    def _style(self, theme: str) -> dict:
        s = dict(THEME_STYLES.get(theme, THEME_STYLES["default"]))
        if self.adaptive_palette:
            bg_deepen = float(self.adaptive_palette.get("bg_deepen", 0.0))
            text_lift = float(self.adaptive_palette.get("text_lift", 0.0))
            sub_lift = float(self.adaptive_palette.get("sub_lift", 0.0))
            if bg_deepen > 0:
                s["bg"] = self._blend_color(s["bg"], (6, 10, 16), bg_deepen)
            if text_lift > 0:
                s["title"] = self._blend_color(s["title"], (255, 255, 255), text_lift)
                s["item"] = self._blend_color(s["item"], (248, 250, 252), text_lift + 0.05)
            if sub_lift > 0:
                s["sub"] = self._blend_color(s["sub"], (236, 241, 247), sub_lift)
        if self.brand_color:
            for key in ("border", "label", "num", "dot", "accent"):
                s[key] = self.brand_color
        return s

    def _blend_color(self, base: tuple[int, int, int], target: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
        amount = max(0.0, min(1.0, float(amount)))
        return tuple(int(round(base[i] + (target[i] - base[i]) * amount)) for i in range(3))

    def _parse_color(self, value, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
        if isinstance(value, (list, tuple)) and len(value) >= 3:
            return tuple(int(v) for v in value[:3])
        if isinstance(value, str):
            raw = value.strip().lstrip("#")
            if len(raw) == 6:
                try:
                    return tuple(int(raw[i:i + 2], 16) for i in (0, 2, 4))
                except ValueError:
                    return fallback
        return fallback

    def _draw_card_surface(self, draw, rect, radius: int, alpha: float, style: dict, border_width: int,
                           layer: str = "structure", accent_side: str | None = None):
        x1, y1, x2, y2 = rect
        surface_alpha = int(255 * alpha)
        if alpha > 0.12:
            surface_alpha = max(surface_alpha, 248)

        bg_main = self._blend_color(style["bg"], (3, 7, 12), 0.24 if layer == "trigger" else 0.18)
        draw.rounded_rectangle(rect, radius=radius, fill=(*bg_main, surface_alpha))

        inner_border = self._blend_color(style["border"], (255, 255, 255), 0.18)
        if border_width > 0:
            draw.rounded_rectangle(
                rect,
                radius=radius,
                outline=(*inner_border, int(182 * alpha)),
                width=border_width,
            )

        if accent_side == "left":
            accent_w = 5
            accent = self._blend_color(style["accent"], (255, 255, 255), 0.04)
            draw.rounded_rectangle(
                [x1 + 12, y1 + 14, x1 + 12 + accent_w, y2 - 14],
                radius=accent_w // 2 + 1,
                fill=(*accent, int(255 * alpha)),
            )

    def _template(self, card: InfoCard) -> dict:
        name = (getattr(card, "template", "") or "").strip()
        if not name:
            return {}
        return dict(self.templates.get(name, {}))

    def _font_preset_name(self, card: InfoCard) -> str:
        template = self._template(card)
        return str(template.get("font_preset", self.card_font_preset) or "default")

    def _font_preset(self, preset_name: str) -> dict:
        return dict(self.font_presets.get(preset_name, self.font_presets.get("default", {})))

    def _build_font(self, size: int, role_cfg: dict) -> DualFont:
        scale = float(role_cfg.get("size_scale", 1.0))
        latin_family = str(role_cfg.get("latin_family", "sans"))
        cjk_family = str(role_cfg.get("cjk_family", "sans"))
        final_size = max(10, int(round(size * scale)))
        return get_font(final_size, latin_family=latin_family, cjk_family=cjk_family)

    def _scaled_font(self, font: Union[DualFont, object], scale: float):
        if abs(scale - 1.0) < 0.001:
            return font
        if isinstance(font, DualFont):
            base_size = getattr(font, "size", 20)
            return get_font(
                max(10, int(round(base_size * scale))),
                latin_family=font.latin_family,
                cjk_family=font.cjk_family,
            )
        return font

    def _fonts(self, card: InfoCard) -> dict:
        preset_name = self._font_preset_name(card)
        if preset_name in self._font_bundle_cache:
            return self._font_bundle_cache[preset_name]

        preset = self._font_preset(preset_name)
        roles = preset.get("card_roles", {})
        bundle = {
            "title": self._build_font(self.card_font_sizes["title"], roles.get("title", {})),
            "body": self._build_font(self.card_font_sizes["body"], roles.get("body", {})),
            "label": self._build_font(self.card_font_sizes["label"], roles.get("label", {})),
            "number": self._build_font(self.card_font_sizes["number"], roles.get("number", {})),
            "stat": self._build_font(self.card_font_sizes["stat"], roles.get("stat", {})),
            "quote": self._build_font(self.card_font_sizes["quote"], roles.get("quote", {})),
            "deco": self._build_font(self.card_font_sizes["deco"], roles.get("deco", {})),
        }
        self._font_bundle_cache[preset_name] = bundle
        return bundle

    def _title_fonts(self) -> dict:
        preset_name = self.title_font_preset or "default"
        if preset_name in self._title_font_bundle_cache:
            return self._title_font_bundle_cache[preset_name]

        preset = self._font_preset(preset_name)
        roles = preset.get("title_card_roles", {})
        bundle = {
            "big_title": self._build_font(self.title_font_sizes["big_title"], roles.get("big_title", {})),
            "label": self._build_font(self.title_font_sizes["label"], roles.get("label", {})),
            "desc": self._build_font(self.title_font_sizes["desc"], roles.get("desc", {})),
        }
        self._title_font_bundle_cache[preset_name] = bundle
        return bundle

    def _metrics(self, card: InfoCard) -> dict:
        style = getattr(card, "style", "list")
        template = self._template(card)
        style_colors = self._style(card.theme)
        surface = template.get("surface", {})
        spacing = template.get("spacing", {})
        quote = template.get("quote", {})
        highlight = template.get("highlight", {})
        steps = template.get("steps", {})
        card_list = template.get("list", {})
        trigger_badge = template.get("trigger_badge", {})
        badge = template.get("badge", {})
        title = template.get("title", {})
        subtitle = template.get("subtitle", {})
        compare = template.get("compare", {})

        return {
            "template_name": str(template.get("name", getattr(card, "template", "") or "")),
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
            "badge_alpha": int(trigger_badge.get("alpha", 220)),
            "badge_prefix": str(trigger_badge.get("prefix", "▶ ")),
            "person_badge_prefix": str(badge.get("prefix", "👤 ")),
            "person_badge_shape": str(badge.get("shape", "pill")),
            "title_scale": float(title.get("font_scale", 1.0)),
            "title_max_lines": int(title.get("max_lines", 3)),
            "subtitle_show": bool(subtitle.get("show", True)),
            "subtitle_scale": float(subtitle.get("font_scale", 1.0)),
            "subtitle_alpha": float(subtitle.get("alpha", 0.80)),
            "compare_divider_width": int(compare.get("divider_width", 1)),
            "compare_divider_alpha": int(compare.get("divider_alpha", 80)),
            "compare_col_a_accent": compare.get("col_a_accent", style_colors["accent"]),
            "compare_col_b_accent": compare.get("col_b_accent", "#FF6B35"),
            "style_override": str(template.get("style", style) or style),
        }

    def _person_subtitle_and_items(self, card: InfoCard) -> tuple[str, list[str]]:
        items = list(card.items or [])
        subtitle = (card.subtitle or "").strip()
        if subtitle:
            return subtitle, items
        if items:
            return str(items[0]).strip(), items[1:]
        return "", []

    def _title_lines(self, card: InfoCard, font, max_width: int) -> list[str]:
        text = (card.title or "").strip()
        if not text:
            return [""]
        lines = self._wrap(text, max_width, font)
        max_lines = max(1, self._metrics(card)["title_max_lines"])
        return lines[:max_lines]

    def _answer_meta(self, card: InfoCard) -> tuple[str, str]:
        answer_text = str(getattr(card, "_answer_text", "") or "").strip()
        answer_label = str(getattr(card, "_answer_label", "") or "").strip()
        return answer_text, answer_label

    def _split_compare_content(self, card: InfoCard) -> tuple[str, str]:
        items = [str(item).strip() for item in (card.items or []) if str(item).strip()]
        if len(items) >= 2:
            return items[0], items[1]

        candidates = []
        if items:
            candidates.append(items[0])
        if card.title:
            candidates.append(card.title)

        pattern = re.compile(r"\s+(?:vs\.?|versus|对比|比较|相比)\s+", re.IGNORECASE)
        for candidate in candidates:
            parts = [part.strip() for part in pattern.split(candidate) if part.strip()]
            if len(parts) >= 2:
                return parts[0], parts[1]

        if items:
            return items[0], card.subtitle or ""
        return card.title or "", card.subtitle or ""

    def _parse_compare_rows(self, card: InfoCard) -> tuple[str, str, list[tuple[str, str, str]]]:
        left_title, right_title = self._split_compare_content(card)
        raw_items = [str(item).strip() for item in (card.items or []) if str(item).strip()]
        body_items = raw_items[2:] if len(raw_items) >= 2 and raw_items[0] == left_title and raw_items[1] == right_title else raw_items
        rows: list[tuple[str, str, str]] = []

        def _split_pair(text: str) -> tuple[str, str] | None:
            for pattern in (r"\s*[|｜]\s*", r"\s+(?:vs\.?|versus|对比|比较|相比)\s+"):
                parts = [part.strip() for part in re.split(pattern, text, maxsplit=1, flags=re.IGNORECASE) if part.strip()]
                if len(parts) >= 2:
                    return parts[0], parts[1]
            return None

        for item in body_items:
            metric_label = ""
            body = item
            if "：" in item:
                metric_label, body = [part.strip() for part in item.split("：", 1)]
            elif ":" in item:
                metric_label, body = [part.strip() for part in item.split(":", 1)]
            pair = _split_pair(body)
            if pair:
                rows.append((metric_label, pair[0], pair[1]))

        return left_title, right_title, rows

    # ── 单张卡 / TitleCard ─────────────────────────────────────────────────

    def render_frame(self, frame, cards, face_side="right",
                     alphas=None, gesture_offset=0,
                     x_offsets=None, y_offsets=None,
                     current_time: float = 0.0):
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
                                          gesture_offset + yo, xo,
                                          current_time=current_time)
        return np.array(pil.convert("RGB"))[..., ::-1]

    # ── 多卡累积列表（主入口）─────────────────────────────────────────────

    def render_frame_multi(self, frame, info_cards, face_side="right",
                           alphas=None, gesture_offset=0, card_sides=None,
                           x_offsets=None, y_offsets=None,
                           current_time: float = 0.0):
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
                pil = self._draw_card(pil, card, side, y, card_h, alpha, num, xo,
                                      current_time=current_time)

        return np.array(pil.convert("RGB"))[..., ::-1]

    # ── 内部：计算卡片高度 ───────────────────────────────────────────────

    def _card_height(self, card: InfoCard) -> int:
        m = self._metrics(card)
        f = self._fonts(card)
        style = m["style_override"]
        h = m["padding_y"] * 2

        if m["template_name"] == "person_card":
            title_font = self._scaled_font(f["title"], m["title_scale"])
            subtitle_font = self._scaled_font(f["body"], m["subtitle_scale"])
            subtitle, detail_items = self._person_subtitle_and_items(card)
            answer_text, answer_label = self._answer_meta(card)
            detail_items = [item for item in detail_items if item.strip() and item.strip() != answer_text]
            if card.label:
                _, lh = get_text_size(card.label, f["label"])
                h += lh + m["label_gap"]
            _, th = get_text_size(card.title or "A", title_font)
            h += th + m["title_gap"] // 2
            if m["subtitle_show"] and subtitle:
                _, sh = get_text_size(subtitle, subtitle_font)
                h += sh + m["item_gap"] + 2
            for item in detail_items[:3]:
                _, ih = get_text_size(item or "A", f["body"])
                h += ih + m["item_gap"]
            if answer_text:
                tag_font = self._scaled_font(f["label"], 0.92)
                answer_font = self._scaled_font(f["body"], 1.05)
                label = answer_label or "提示"
                lw, lh = get_text_size(label, tag_font)
                chip_h = lh + 6
                chip_w = lw + 14
                answer_max_w = max(80, self.card_w - m["padding_x"] * 2 - chip_w - 10)
                answer_lines = self._wrap(answer_text, answer_max_w, answer_font)
                _, ah = get_text_size("A", answer_font)
                h += chip_h + 10
                h += len(answer_lines) * (ah + 2)
            return h

        if m["template_name"] == "compare_card":
            title_font = self._scaled_font(f["title"], m["title_scale"])
            left_text, right_text, compare_rows = self._parse_compare_rows(card)
            body_font = f["body"]
            if card.label:
                _, lh = get_text_size(card.label, f["label"])
                h += lh + m["label_gap"]
            if card.title:
                _, th = get_text_size(card.title or "A", title_font)
                h += th + m["title_gap"]
            col_w = max(120, (self.card_w - m["padding_x"] * 2 - 24) // 2)
            _, header_h = get_text_size("A", body_font)
            h += header_h + 18
            if compare_rows:
                metric_font_h = get_text_size("A", f["label"])[1]
                _, row_h = get_text_size("A", body_font)
                for metric_label, left_value, right_value in compare_rows[:4]:
                    if metric_label:
                        metric_lines = self._wrap(metric_label, self.card_w - m["padding_x"] * 2, f["label"])
                        h += len(metric_lines) * (metric_font_h + 2) + 4
                    left_lines = self._wrap(left_value or "—", col_w, body_font)
                    right_lines = self._wrap(right_value or "—", col_w, body_font)
                    row_cnt = max(len(left_lines), len(right_lines), 1)
                    h += row_cnt * (row_h + m["item_gap"]) + 10
            else:
                left_lines = self._wrap(left_text, col_w, body_font)
                right_lines = self._wrap(right_text, col_w, body_font)
                row_cnt = max(len(left_lines), len(right_lines), 1)
                _, row_h = get_text_size("A", body_font)
                h += row_cnt * (row_h + m["item_gap"])
            return h

        if style == "quote":
            # 装饰引号行 + 引言正文 + 分隔线 + 来源
            _, qh = get_text_size("❝", f["deco"])
            h += qh + 4
            lines = self._wrap(card.title or "", self.card_w - m["padding_x"] * 2 - 8, f["quote"])
            for ln in lines:
                _, lh = get_text_size(ln or "A", f["quote"])
                h += lh + 4
            if card.subtitle:
                _, sh = get_text_size(card.subtitle, f["body"])
                h += sh + 12
            return h

        if style == "stats":
            if card.label:
                _, lh = get_text_size(card.label, f["label"])
                h += lh + m["label_gap"]
            _, th = get_text_size(card.title or "A", f["body"])
            h += th + m["title_gap"]
            stat_text = card.items[0] if card.items else ""
            _, sh = get_text_size(stat_text or "0", f["stat"])
            h += sh + m["title_gap"]
            for item in card.items[1:]:
                _, ih = get_text_size(item or "A", f["body"])
                h += ih + m["item_gap"]
            return h

        if style == "highlight":
            answer_text, _ = self._answer_meta(card)
            if card.label:
                _, lh = get_text_size(card.label, f["label"])
                h += lh + m["label_gap"]
            title_lines = self._title_lines(card, f["title"], self.card_w - m["padding_x"] * 2 - m["highlight_bar_width"] - 4)
            for idx, line in enumerate(title_lines):
                _, th = get_text_size(line or "A", f["title"])
                h += th + (2 if idx < len(title_lines) - 1 else 0)
            h += m["title_gap"]
            for item in (card.items or []):
                _, ih = get_text_size(item or "A", f["body"])
                h += ih + m["item_gap"]
            if card.subtitle and not card.items:
                _, sh = get_text_size(card.subtitle, f["body"])
                h += sh + m["item_gap"]
            if answer_text:
                _, ah = get_text_size(answer_text or "A", f["body"])
                h += ah + m["item_gap"] + 10
            return h

        if style == "steps":
            if card.title:
                _, th = get_text_size(card.title, f["label"])
                h += th + m["title_gap"]
            for item in (card.items or []):
                _, nh = get_text_size("①", f["number"])
                _, ih = get_text_size(item or "A", f["body"])
                h += max(nh, ih) + m["item_gap"] + 4
            return h

        # default: list
        if card.label:
            _, lh = get_text_size(card.label, f["label"])
            h += lh + m["label_gap"]
        nw = 0
        if getattr(card, "style", "list") == "list":
            _, num_w = get_text_size("①", f["number"])
            nw = num_w + m["list_number_gap"]
        _, nh = get_text_size("①", f["number"])
        title_lines = self._title_lines(card, f["title"], self.card_w - m["padding_x"] * 2 - nw - 6)
        title_block_h = 0
        for idx, line in enumerate(title_lines):
            _, th = get_text_size(line or "A", f["title"])
            title_block_h += th + (2 if idx < len(title_lines) - 1 else 0)
        h += max(nh, title_block_h) + m["title_gap"] // 2
        h += 4
        for item in (card.items or []):
            _, ih = get_text_size(item or "A", f["body"])
            h += ih + m["item_gap"]
        if card.subtitle and not card.items:
            _, sh = get_text_size(card.subtitle, f["body"])
            h += sh + m["title_gap"]
        return h

    # ── 内部：单张卡渲染（非列表模式）───────────────────────────────────

    def _render_single(self, pil, card, side, alpha, gesture_offset, x_offset=0,
                       current_time: float = 0.0):
        h = self._card_height(card)
        return self._draw_card(pil, card, side,
                               self.top_offset + gesture_offset, h, alpha,
                               list_num="", x_offset=x_offset,
                               current_time=current_time)

    # ── 核心绘制：按 style 分支 ──────────────────────────────────────────

    def _draw_card(self, pil, card: InfoCard, side: str, y: int,
                   card_h: int, alpha: float,
                   list_num: str = "", x_offset: int = 0,
                   current_time: float = 0.0) -> Image.Image:
        style = self._metrics(card)["style_override"]
        template_name = self._metrics(card)["template_name"]

        # mask_reveal：需要对卡片做水平裁剪，先快照
        mask_progress = self._anim_engine.get_mask_reveal_progress(card, current_time)
        need_mask = mask_progress < 0.999
        pil_before = pil.copy() if need_mask else None

        # quote_build：正文独立 alpha
        quote_body_alpha = self._anim_engine.get_quote_body_alpha(card, current_time)

        if template_name == "person_card":
            pil = self._draw_person_card(pil, card, side, y, card_h, alpha, list_num, x_offset)
        elif template_name == "compare_card":
            pil = self._draw_compare_card(pil, card, side, y, card_h, alpha, x_offset)
        elif style == "quote":
            pil = self._draw_quote(pil, card, side, y, card_h, alpha, x_offset,
                                   body_alpha=quote_body_alpha)
        elif style == "stats":
            pil = self._draw_stats(pil, card, side, y, card_h, alpha, x_offset,
                                   current_time=current_time)
        elif style == "highlight":
            pil = self._draw_highlight(pil, card, side, y, card_h, alpha, x_offset)
        elif style == "steps":
            pil = self._draw_steps(pil, card, side, y, card_h, alpha, x_offset)
        else:
            pil = self._draw_list(pil, card, side, y, card_h, alpha, list_num, x_offset,
                                  current_time=current_time)

        # 触发卡：右上角关键词角标
        if getattr(card, "layer", "structure") == "trigger":
            kw = getattr(card, "trigger_keyword", "") or card.title[:6]
            if kw:
                pil = self._draw_trigger_badge(pil, card, side, y, card_h,
                                               alpha, kw, x_offset)

        # mask_reveal 后处理：用快照还原被裁剪的区域
        if need_mask and pil_before is not None:
            card_x  = self._card_x(side) + x_offset
            visible_w = int(self.card_w * mask_progress)
            clip_x  = card_x + visible_w          # 从这里开始还原为背景
            if clip_x < self.w:
                # 将 pil_before 中裁剪区域粘回
                clip_region = pil_before.crop((clip_x, y, self.w, y + card_h))
                pil.paste(clip_region, (clip_x, y))

        return pil

    def _draw_trigger_badge(self, pil, card, side, y, card_h,
                            alpha, keyword, x_offset=0) -> Image.Image:
        """在触发卡右上角绘制更克制的关键词角标。"""
        s   = self._style(card.theme)
        m   = self._metrics(card)
        f   = self._fonts(card)
        cx  = self._card_x(side) + x_offset  # 卡片左边缘 x

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        # 计算角标文字和尺寸
        badge_text = f"{m['badge_prefix']}{keyword}"
        bw, bh = get_text_size(badge_text, f["label"])
        bpad_x, bpad_y = 7, 3
        badge_w = bw + bpad_x * 2
        badge_h = bh + bpad_y * 2

        # 角标位置：卡片右上角内侧，避免与上方结构卡重叠
        badge_x = cx + self.card_w - badge_w - 12
        badge_y = y + 10

        badge_fill = self._blend_color(s["bg"], (10, 18, 26), 0.22)
        badge_border = self._blend_color(s["accent"], (255, 255, 255), 0.10)
        draw.rounded_rectangle(
            [badge_x, badge_y, badge_x + badge_w, badge_y + badge_h],
            radius=badge_h // 2,
            fill=(*badge_fill, int(245 * alpha)),
            outline=(*badge_border, int(210 * alpha)),
            width=1,
        )
        _draw(draw, (badge_x + bpad_x, badge_y + bpad_y),
              badge_text, f["label"],
              (*s["accent"], int(255 * alpha)))

        return Image.alpha_composite(pil, layer)

    def _bg_alpha(self, card, alpha: float) -> int:
        """卡片面板改为实底，避免真实背景纹理透入卡片。"""
        return int(255 * alpha)

    # ── 样式 1：list（默认要点列表）──────────────────────────────────────

    def _draw_list(self, pil, card, side, y, card_h, alpha,
                   list_num="", x_offset=0, current_time: float = 0.0):
        s  = self._style(card.theme)
        m  = self._metrics(card)
        f  = self._fonts(card)
        x  = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)

        # 检查动效 preset
        _preset_name = str(self._anim_engine._resolve_preset_name(card))
        use_stagger = _preset_name == "stagger_list"
        use_scan    = _preset_name == "scan_highlight"

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        self._draw_card_surface(draw, rect, m["radius"], ba / 255.0, s, m["border_width"],
                                layer=getattr(card, "layer", "structure"), accent_side=None)

        tx = x + m["padding_x"]
        ty = y + m["padding_y"]

        if card.label:
            _draw(draw, (tx, ty), card.label, f["label"],
                  (*s["label"], int(255 * alpha)))
            _, lh = get_text_size(card.label, f["label"])
            ty += lh + m["label_gap"]

        nw = 0
        if list_num:
            _draw(draw, (tx, ty), list_num, f["number"],
                  (*s["num"], int(255 * alpha)))
            nw, nh = get_text_size(list_num, f["number"])
            nw += m["list_number_gap"]
        else:
            nh = 0

        title_lines = self._title_lines(card, f["title"], self.card_w - m["padding_x"] * 2 - nw - 6)
        title_heights = [get_text_size(line or "A", f["title"])[1] for line in title_lines]
        title_block_h = sum(title_heights) + max(0, len(title_lines) - 1) * 2
        title_y = ty + max(0, (nh - title_block_h) // 2)
        line_y = title_y
        for idx, line in enumerate(title_lines):
            if use_scan and idx == 0:
                self._draw_scan_title(draw, card, line, tx + nw, line_y,
                                      f["title"], s["title"], s["num"],
                                      card.highlight_words or [], current_time)
            else:
                self._draw_hl(draw, line, tx + nw, line_y,
                              f["title"], s["title"], card.highlight_words, s["num"])
            line_y += title_heights[idx] + 2
        ty += max(nh, title_block_h) + m["title_gap"] + 8

        if card.items:
            for i, item in enumerate(card.items):
                # stagger_list：每一项独立 alpha
                if use_stagger:
                    item_a = self._anim_engine.get_item_alpha(card, i, current_time)
                else:
                    item_a = alpha

                if item_a <= 0.01:
                    _, ih = get_text_size(item or "A", f["body"])
                    ty += ih + m["item_gap"]
                    continue

                dot_x = tx + nw
                _draw(draw, (dot_x, ty), "· ", f["body"],
                      (*s["dot"], int(220 * item_a)))
                dw, _ = get_text_size("· ", f["body"])
                self._draw_hl(draw, item, dot_x + dw, ty,
                              f["body"], s["item"],
                              card.highlight_words, s["num"],
                              alpha_override=item_a)
                _, ih = get_text_size(item or "A", f["body"])
                ty += ih + m["item_gap"]
        elif card.subtitle:
            _draw(draw, (tx + nw, ty), card.subtitle, f["body"],
                  (*s["sub"], int(205 * alpha)))

        return Image.alpha_composite(pil, layer)

    def _draw_person_card(self, pil, card, side, y, card_h, alpha,
                          list_num="", x_offset=0):
        s = self._style(card.theme)
        m = self._metrics(card)
        f = self._fonts(card)
        x = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)
        title_font = self._scaled_font(f["title"], m["title_scale"])
        subtitle_font = self._scaled_font(f["body"], m["subtitle_scale"])
        subtitle, detail_items = self._person_subtitle_and_items(card)
        answer_text, answer_label = self._answer_meta(card)
        detail_items = [item for item in detail_items if item.strip() and item.strip() != answer_text]

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        self._draw_card_surface(draw, rect, m["radius"], ba / 255.0, s, m["border_width"],
                                layer="trigger", accent_side=None)

        tx = x + m["padding_x"]
        ty = y + m["padding_y"]

        if card.label:
            _draw(draw, (tx, ty), card.label, f["label"], (*s["label"], int(255 * alpha)))
            _, lh = get_text_size(card.label, f["label"])
            ty += lh + m["label_gap"]

        badge_text = m["person_badge_prefix"].strip() or "👤"
        badge_d = 38
        badge_x = tx
        badge_y = ty + 10
        badge_fill = (*s["accent"], int(220 * alpha))
        if m["person_badge_shape"] == "pill":
            draw.rounded_rectangle(
                [badge_x, badge_y, badge_x + 56, badge_y + badge_d],
                radius=badge_d // 2,
                fill=badge_fill,
            )
            bw, bh = get_text_size(badge_text, f["label"])
            _draw(
                draw,
                (badge_x + (56 - bw) // 2, badge_y + (badge_d - bh) // 2),
                badge_text,
                f["label"],
                (255, 255, 255, int(255 * alpha)),
            )
            title_x = badge_x + 72
        else:
            draw.ellipse([badge_x, badge_y, badge_x + badge_d, badge_y + badge_d], fill=badge_fill)
            bw, bh = get_text_size(badge_text, f["label"])
            _draw(
                draw,
                (badge_x + (badge_d - bw) // 2, badge_y + (badge_d - bh) // 2),
                badge_text,
                f["label"],
                (255, 255, 255, int(255 * alpha)),
            )
            title_x = badge_x + badge_d + 14

        header_top = ty
        title_lines = self._wrap(card.title or "", self.card_w - (title_x - x) - m["padding_x"], title_font)
        if m["title_max_lines"] > 0:
            title_lines = title_lines[:m["title_max_lines"]]
        title_bottom = header_top
        for line in title_lines:
            self._draw_hl(draw, line, title_x, title_bottom, title_font, s["title"], card.highlight_words, s["accent"])
            _, th = get_text_size(line or "A", title_font)
            title_bottom += th + 2

        content_top = max(badge_y + badge_d, title_bottom) + 12

        if m["subtitle_show"] and subtitle:
            subtitle_color = (*s["sub"], int(255 * alpha * m["subtitle_alpha"]))
            _draw(draw, (title_x, content_top), subtitle, subtitle_font, subtitle_color)
            _, sh = get_text_size(subtitle, subtitle_font)
            ty = content_top + sh + m["item_gap"] + 8
        else:
            ty = content_top + m["item_gap"] + 8

        if list_num:
            _draw(draw, (tx, ty), list_num, f["number"], (*s["num"], int(230 * alpha)))
            nw, nh = get_text_size(list_num, f["number"])
            text_x = tx + nw + m["list_number_gap"]
        else:
            text_x = tx
            nh = 0

        first_detail = True
        for idx, item in enumerate(detail_items[:2]):
            dot = "• " if idx == 0 and not list_num else "· "
            body_font = self._scaled_font(f["body"], 1.06)
            if first_detail:
                tag_font = self._scaled_font(f["label"], 0.9)
                tag_text = "背景"
                tw, th = get_text_size(tag_text, tag_font)
                chip_h = th + 6
                chip_w = tw + 14
                draw.rounded_rectangle(
                    [text_x, ty + 1, text_x + chip_w, ty + chip_h],
                    radius=chip_h // 2,
                    fill=(*self._blend_color(s["bg"], s["border"], 0.18), int(245 * alpha)),
                    outline=(*self._blend_color(s["border"], (255, 255, 255), 0.08), int(160 * alpha)),
                    width=1,
                )
                _draw(draw, (text_x + 7, ty + 4), tag_text, tag_font, (*s["sub"], int(255 * alpha)))
                content_x = text_x + chip_w + 10
                first_detail = False
            else:
                _draw(draw, (text_x, ty), dot, body_font, (*s["dot"], int(228 * alpha)))
                dw, _ = get_text_size(dot, body_font)
                content_x = text_x + dw
            self._draw_hl(draw, item, content_x, ty, body_font, s["item"], card.highlight_words, s["accent"])
            _, ih = get_text_size(item or "A", body_font)
            ty += max(ih, nh) + m["item_gap"] + 2

        if answer_text:
            ty += 10
            tag_font = self._scaled_font(f["label"], 1.02)
            answer_font = self._scaled_font(f["body"], 1.14)
            label = answer_label or "要点"
            lw, lh = get_text_size(label, tag_font)
            chip_h = lh + 6
            chip_w = lw + 14
            divider_y = ty - 6
            divider_color = self._blend_color(s["border"], (255, 255, 255), 0.12)
            draw.line(
                [text_x, divider_y, x + self.card_w - m["padding_x"], divider_y],
                fill=(*divider_color, int(168 * alpha)),
                width=1,
            )
            draw.rounded_rectangle(
                [text_x, ty + 1, text_x + chip_w, ty + chip_h],
                radius=chip_h // 2,
                fill=(*s["accent"], int(210 * alpha)),
            )
            _draw(draw, (text_x + 7, ty + 4), label, tag_font, (255, 255, 255, int(255 * alpha)))
            ans_x = text_x + chip_w + 10
            answer_max_w = max(80, x + self.card_w - m["padding_x"] - ans_x)
            answer_lines = self._wrap(answer_text, answer_max_w, answer_font)
            line_y = ty + 1
            for line in answer_lines:
                self._draw_hl(draw, line, ans_x, line_y, answer_font, s["accent"], card.highlight_words, s["title"])
                _, ah = get_text_size(line or "A", answer_font)
                line_y += ah + 2

        return Image.alpha_composite(pil, layer)

    def _draw_compare_card(self, pil, card, side, y, card_h, alpha, x_offset=0):
        s = self._style(card.theme)
        m = self._metrics(card)
        f = self._fonts(card)
        x = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)
        title_font = self._scaled_font(f["title"], m["title_scale"])
        left_text, right_text, compare_rows = self._parse_compare_rows(card)
        col_a = self._parse_color(m["compare_col_a_accent"], s["accent"])
        col_b = self._parse_color(m["compare_col_b_accent"], s["border"])

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        self._draw_card_surface(draw, rect, m["radius"], ba / 255.0, s, m["border_width"],
                                layer=getattr(card, "layer", "structure"), accent_side=None)

        tx = x + m["padding_x"]
        ty = y + m["padding_y"]

        if card.label:
            _draw(draw, (tx, ty), card.label, f["label"], (*s["label"], int(255 * alpha)))
            _, lh = get_text_size(card.label, f["label"])
            ty += lh + m["label_gap"]

        if card.title:
            self._draw_hl(draw, card.title, tx, ty, title_font, s["title"], card.highlight_words, s["accent"])
            _, th = get_text_size(card.title or "A", title_font)
            ty += th + m["title_gap"] + 4

        content_w = self.card_w - m["padding_x"] * 2
        divider_gap = 12
        divider_x = tx + content_w // 2
        col_w = max(120, (content_w - divider_gap * 2) // 2)
        left_x = tx
        right_x = divider_x + divider_gap

        draw.line(
            [divider_x, ty - 2, divider_x, y + card_h - m["padding_y"]],
            fill=(*s["border"], int(m["compare_divider_alpha"] * alpha)),
            width=m["compare_divider_width"],
        )

        header_h = get_text_size("A", f["body"])[1] + 8

        def draw_header(col_x: int, text: str, accent: tuple[int, int, int]):
            chip_w = min(max(72, int(col_w * 0.56)), col_w)
            draw.rounded_rectangle(
                [col_x, ty, col_x + chip_w, ty + header_h],
                radius=header_h // 2,
                fill=(*accent, int(220 * alpha)),
            )
            _draw(draw, (col_x + 10, ty + 4), text or "—", f["body"], (9, 14, 21, int(255 * alpha)))

        draw_header(left_x, left_text, col_a)
        draw_header(right_x, right_text, col_b)
        ty += header_h + 10

        if compare_rows:
            for metric_label, left_value, right_value in compare_rows[:4]:
                if metric_label:
                    for line in self._wrap(metric_label, content_w, f["label"])[:2]:
                        _draw(draw, (tx, ty), line, f["label"], (*s["label"], int(220 * alpha)))
                        _, metric_h = get_text_size(line or "A", f["label"])
                        ty += metric_h + 2
                    ty += 2

                left_lines = self._wrap(left_value or "—", col_w, f["body"])
                right_lines = self._wrap(right_value or "—", col_w, f["body"])
                row_cnt = max(len(left_lines), len(right_lines), 1)
                _, row_h = get_text_size("A", f["body"])

                for idx in range(row_cnt):
                    left_line = left_lines[idx] if idx < len(left_lines) else ""
                    right_line = right_lines[idx] if idx < len(right_lines) else ""
                    if left_line:
                        self._draw_hl(draw, left_line, left_x, ty, f["body"], s["item"], card.highlight_words, col_a)
                    if right_line:
                        self._draw_hl(draw, right_line, right_x, ty, f["body"], s["item"], card.highlight_words, col_b)
                    ty += row_h + m["item_gap"]
                ty += 8
        else:
            def draw_column(col_x: int, text: str, accent: tuple[int, int, int]):
                lines = self._wrap(text or "—", col_w, f["body"])
                line_y = ty
                for line in lines[:3]:
                    self._draw_hl(draw, line, col_x, line_y, f["body"], s["item"], card.highlight_words, accent)
                    _, line_h = get_text_size(line or "A", f["body"])
                    line_y += line_h + m["item_gap"]

            draw_column(left_x, left_text, col_a)
            draw_column(right_x, right_text, col_b)

        return Image.alpha_composite(pil, layer)

    # ── 样式 2：quote（引言/金句卡）──────────────────────────────────────

    def _draw_quote(self, pil, card, side, y, card_h, alpha, x_offset=0,
                    body_alpha: float = -1.0):
        """
        body_alpha: 正文部分的独立 alpha（用于 quote_build 动效）。
                    -1.0 表示使用整卡 alpha（向后兼容默认值）。
        """
        s  = self._style(card.theme)
        m  = self._metrics(card)
        f  = self._fonts(card)
        x  = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)
        ba_body = alpha if body_alpha < 0 else body_alpha  # 正文 alpha

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        self._draw_card_surface(draw, rect, m["radius"], ba / 255.0, s, 0,
                                layer=getattr(card, "layer", "structure"), accent_side=None)
        # 左侧粗竖线装饰
        bar_x = x + 1 if m["border_width"] > 0 else x
        draw.rectangle([bar_x, y + 6, bar_x + m["quote_bar_width"], y + card_h - 6],
                       fill=(*s["accent"], int(230 * alpha)))

        tx = x + m["padding_x"] + 8
        ty = y + m["padding_y"]

        # 装饰引号（跟随整卡 alpha）
        _draw(draw, (tx, ty), "❝", f["deco"],
              (*s["accent"], int(180 * alpha)))
        _, qh = get_text_size("❝", f["deco"])
        ty += qh + 4

        # 引言正文（使用 ba_body，quote_build 时延迟淡入）
        lines = self._wrap(card.title or "", self.card_w - m["padding_x"] * 2 - 8, f["quote"])
        for ln in lines:
            self._draw_hl(draw, ln, tx, ty, f["quote"],
                          s["title"], card.highlight_words, s["accent"],
                          alpha_override=ba_body)
            _, lh = get_text_size(ln or "A", f["quote"])
            ty += lh + 4

        # 分隔线 + 来源（使用 ba_body）
        if card.subtitle:
            ty += 8
            draw.line([tx, ty, x + self.card_w - m["padding_x"], ty],
                      fill=(*s["accent"], int(m["quote_separator_alpha"] * ba_body)), width=1)
            ty += 8
            _draw(draw, (tx, ty), f"— {card.subtitle}", f["body"],
                  (*s["sub"], int(200 * ba_body)))

        return Image.alpha_composite(pil, layer)

    # ── 样式 3：stats（数据卡）───────────────────────────────────────────

    def _draw_stats(self, pil, card, side, y, card_h, alpha, x_offset=0,
                    current_time: float = 0.0):
        s  = self._style(card.theme)
        m  = self._metrics(card)
        f  = self._fonts(card)
        x  = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        self._draw_card_surface(draw, rect, m["radius"], ba / 255.0, s, m["border_width"],
                                layer=getattr(card, "layer", "structure"), accent_side=None)

        tx = x + m["padding_x"]
        ty = y + m["padding_y"]

        # 标签
        if card.label:
            _draw(draw, (tx, ty), card.label, f["label"],
                  (*s["label"], int(255 * alpha)))
            _, lh = get_text_size(card.label, f["label"])
            ty += lh + m["label_gap"]

        # 指标名称（小字）
        if card.title:
            _draw(draw, (tx, ty), card.title, f["body"],
                  (*s["sub"], int(200 * alpha)))
            _, th = get_text_size(card.title, f["body"])
            ty += th + m["title_gap"]

        # 主数据（超大字，居中）—— number_roll 时按进度滚动显示
        raw_stat = card.items[0] if card.items else ""
        stat_text = self._anim_engine.get_rolled_stat(card, raw_stat, current_time) \
                    if raw_stat else ""
        if stat_text:
            sw, sh = get_text_size(stat_text, f["stat"])
            stat_x = x + (self.card_w - sw) // 2
            _draw(draw, (stat_x, ty), stat_text, f["stat"],
                  (*s["accent"], int(255 * alpha)))
            ty += sh + m["title_gap"]

        # 补充说明（items[1:]）
        for item in (card.items[1:] if card.items else []):
            iw, ih = get_text_size(item or "A", f["body"])
            item_x = x + (self.card_w - iw) // 2
            _draw(draw, (item_x, ty), item, f["body"],
                  (*s["item"], int(180 * alpha)))
            ty += ih + m["item_gap"]

        return Image.alpha_composite(pil, layer)

    # ── 样式 4：highlight（重点提示卡）──────────────────────────────────

    def _draw_highlight(self, pil, card, side, y, card_h, alpha, x_offset=0):
        s  = self._style(card.theme)
        m  = self._metrics(card)
        f  = self._fonts(card)
        x  = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        self._draw_card_surface(draw, rect, m["radius"], ba / 255.0, s, 0,
                                layer=getattr(card, "layer", "structure"), accent_side="left")
        # 粗左边框（8px 强调）
        draw.rectangle([x, y + m["radius"], x + m["highlight_bar_width"], y + card_h - m["radius"]],
                       fill=(*s["accent"], int(255 * alpha)))
        draw.rectangle([x, y + m["radius"] // 2, x + m["highlight_bar_width"], y + card_h - m["radius"] // 2],
                       fill=(*s["accent"], int(255 * alpha)))

        tx = x + m["padding_x"] + m["highlight_bar_width"]
        ty = y + m["padding_y"]
        answer_text, answer_label = self._answer_meta(card)

        if card.label:
            _draw(draw, (tx, ty), card.label, f["label"],
                  (*s["accent"], int(255 * alpha)))
            _, lh = get_text_size(card.label, f["label"])
            ty += lh + m["label_gap"]

        title_lines = self._title_lines(card, f["title"], self.card_w - m["padding_x"] * 2 - m["highlight_bar_width"] - 4)
        for line in title_lines:
            self._draw_hl(draw, line, tx, ty,
                          f["title"], s["title"], card.highlight_words, s["accent"])
            _, th = get_text_size(line or "A", f["title"])
            ty += th + 2
        ty += max(0, m["title_gap"] - 2)

        # 要点（无项目符号，干净排列）
        if card.items:
            for item in card.items:
                self._draw_hl(draw, item, tx, ty,
                              f["body"], s["item"],
                              card.highlight_words, s["accent"])
                _, ih = get_text_size(item or "A", f["body"])
                ty += ih + m["item_gap"]
        elif card.subtitle:
            _draw(draw, (tx, ty), card.subtitle, f["body"],
                  (*s["sub"], int(200 * alpha)))

        if answer_text:
            ty += 4
            tag_font = self._scaled_font(f["label"], 0.88)
            answer_font = self._scaled_font(f["body"], 1.0)
            label = answer_label or "提示"
            lw, lh = get_text_size(label, tag_font)
            chip_h = lh + 6
            chip_w = lw + 14
            draw.rounded_rectangle(
                [tx, ty + 1, tx + chip_w, ty + chip_h],
                radius=chip_h // 2,
                fill=(*s["accent"], int(210 * alpha)),
            )
            _draw(draw, (tx + 7, ty + 4), label, tag_font, (255, 255, 255, int(255 * alpha)))
            self._draw_hl(draw, answer_text, tx + chip_w + 10, ty + 1,
                          answer_font, s["accent"], card.highlight_words, s["title"])

        return Image.alpha_composite(pil, layer)

    # ── 样式 5：steps（步骤卡）──────────────────────────────────────────

    def _draw_steps(self, pil, card, side, y, card_h, alpha, x_offset=0):
        s  = self._style(card.theme)
        m  = self._metrics(card)
        f  = self._fonts(card)
        x  = self._card_x(side) + x_offset
        ba = self._bg_alpha(card, alpha)

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)

        rect = [x, y, x + self.card_w, y + card_h]
        self._draw_card_surface(draw, rect, m["radius"], ba / 255.0, s, m["border_width"],
                                layer=getattr(card, "layer", "structure"), accent_side=None)

        tx = x + m["padding_x"]
        ty = y + m["padding_y"]

        # 可选标题行
        if card.title:
            _draw(draw, (tx, ty), card.title, f["label"],
                  (*s["sub"], int(200 * alpha)))
            _, th = get_text_size(card.title, f["label"])
            ty += th + m["title_gap"]

        items = card.items or []
        step_nums = ["①","②","③","④","⑤","⑥","⑦","⑧","⑨","⑩"]
        _, num_h  = get_text_size("①", f["number"])
        _, item_h = get_text_size("A", f["body"])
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
            nw, _ = get_text_size(num_str, f["number"])
            _draw(draw, (cx - nw // 2, cy - num_h // 2), num_str,
                  f["number"], (255, 255, 255, int(255 * alpha)))
            # 步骤文字
            text_x = tx + nr * 2 + 10
            self._draw_hl(draw, item, text_x, ty + (row_h - item_h) // 2,
                          f["body"], s["item"],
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
        fonts = self._title_fonts()
        x = (self.w // 2 if side == "right" else t.get("left_margin", 24)) + x_offset
        y = t.get("top_margin", 60) + gesture_offset

        layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        draw  = ImageDraw.Draw(layer)
        ta    = int(255 * alpha)

        title_lines = card.big_title.split("\n")
        panel_max_w = int(self.w * 0.42)
        desc_lines = []
        max_w = 0
        total_h = 0
        for line in title_lines:
            lw, lh = get_text_size(line or "A", fonts["big_title"])
            max_w = max(max_w, lw)
            total_h += lh + 4
        label_h = 0
        label_w = 0
        if card.label:
            label_w, label_h = get_text_size(card.label, fonts["label"])
            total_h += label_h + 8
            max_w = max(max_w, label_w)
        desc_h = 0
        desc_w = 0
        if card.description:
            desc_wrap_w = max(180, panel_max_w - 64)
            desc_lines = self._wrap(card.description, desc_wrap_w, fonts["desc"])
            for line in desc_lines:
                lw, lh = get_text_size(line or "A", fonts["desc"])
                desc_w = max(desc_w, lw)
                desc_h += lh + 2
            total_h += desc_h + 18
            max_w = max(max_w, min(desc_w, desc_wrap_w))

        panel_content_w = min(max_w, panel_max_w - 64)
        panel_right = x + panel_content_w + 48

        panel = [x - 28, y - 24, panel_right, y + total_h + 26]
        draw.rounded_rectangle(panel, radius=30, fill=(7, 12, 18, int(252 * alpha)))
        draw.rounded_rectangle(panel, radius=30, outline=(*s["border"], int(110 * alpha)), width=1)

        x += 12

        if card.label:
            label_w, label_h = get_text_size(card.label, fonts["label"])
            draw.line(
                [x, y + label_h // 2 + 2, x + 20, y + label_h // 2 + 2],
                fill=(*s["accent"], int(228 * alpha)),
                width=3,
            )
            _draw(draw, (x + 28, y), card.label, fonts["label"],
                  ((*s["accent"], ta)))
            _, lh = get_text_size(card.label, fonts["label"])
            y += lh + 18

        for line in title_lines:
            self._draw_hl(draw, line, x, y, fonts["big_title"],
                          s["title"], card.highlight_words, s["num"])
            _, lh = get_text_size(line or "A", fonts["big_title"])
            y += lh + 6

        if desc_lines:
            y += 18
            desc_fill = (*self._blend_color(s["sub"], s["title"], 0.24), ta)
            for line in desc_lines:
                _draw(draw, (x, y), line, fonts["desc"], desc_fill)
                _, lh = get_text_size(line or "A", fonts["desc"])
                y += lh + 2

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

    def _scan_title_tokens(self, text: str) -> list[tuple[str, int, int]]:
        """
        为 scan_highlight 提供更适合中文的切分：
        - 中文按单字切，扫光更细腻
        - 连续英文/数字按词切
        - 空白保留，便于维持原始排版宽度
        """
        if not text:
            return []

        tokens: list[tuple[str, int, int]] = []
        i = 0
        length = len(text)
        while i < length:
            ch = text[i]
            if ch.isspace():
                j = i + 1
                while j < length and text[j].isspace():
                    j += 1
                tokens.append((text[i:j], i, j))
                i = j
                continue

            if re.match(r"[A-Za-z0-9]", ch):
                j = i + 1
                while j < length and re.match(r"[A-Za-z0-9_./:+-]", text[j]):
                    j += 1
                tokens.append((text[i:j], i, j))
                i = j
                continue

            tokens.append((ch, i, i + 1))
            i += 1

        return tokens

    def _draw_scan_title(self, draw, card, text, x, y, font,
                         base_color, hl_color, keywords, current_time: float):
        """
        scan_highlight 动效下逐片段绘制标题，每个片段根据扫光位置有不同亮度。
        中文按单字扫光，英文/数字按词扫光，总宽度归一化为 [0,1]。
        """
        if not text:
            return
        tokens = self._scan_title_tokens(text)
        # 先预测量总宽（含空格）
        total_w, _ = get_text_size(text, font)
        if total_w <= 0:
            _draw(draw, (x, y), text, font, (*base_color, 255))
            return

        hl = set()
        for kw in (keywords or []):
            for m in re.finditer(re.escape(kw), text):
                hl.update(range(m.start(), m.end()))

        cx = x
        for token, start, end in tokens:
            if not token:
                continue

            ww, _ = get_text_size(token, font)
            if token.isspace():
                cx += ww
                continue

            token_center_x = (cx - x) + ww / 2.0
            char_pos = min(1.0, max(0.0, token_center_x / total_w))
            char_a = self._anim_engine.get_scan_char_alpha(card, char_pos, current_time)
            a = int(255 * char_a)
            if any(idx in hl for idx in range(start, end)):
                _draw(draw, (cx, y), token, font, (*hl_color, a))
            else:
                _draw(draw, (cx, y), token, font, (*base_color, a))
            cx += ww

    def _draw_hl(self, draw, text, x, y, font, base_color,
                 keywords, hl_color, alpha_override: float = 1.0):
        a = int(255 * alpha_override)
        if not keywords:
            _draw(draw, (x, y), text, font, (*base_color, a))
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
            _draw(draw, (cx, y), chunk, font, (*col, a))
            cw, _ = get_text_size(chunk, font)
            cx += cw
            i   = j
