"""
动画引擎 - 信息卡淡入/淡出 + 滑入/弹出过渡

动画类型（card.animation 字段）：
  fade  : 纯淡入淡出（默认）
  slide : 从卡片所在侧滑入（右侧卡从右进，左侧卡从左进）
  pop   : 从下方弹出并淡入

过渡阶段：
  fade_in  期间：alpha 0→1，同时按动画类型应用位置偏移
  fade_out 期间：alpha 1→0
  中间稳定期：alpha=1，offset=0
"""
import math
from typing import Union

from src.infocard.template_registry import load_card_templates
from src.utils.animation_presets import load_animation_presets


class AnimationEngine:
    """
    管理每张信息卡的 alpha + 位移偏移，供渲染器合成时使用。

    使用方式：
        engine = AnimationEngine()
        alpha   = engine.get_alpha(card, current_time)
        x_off   = engine.get_x_offset(card, current_time, side="right")
        y_off   = engine.get_y_offset(card, current_time)
    """

    def __init__(self, config: dict | None = None):
        self.config = config or {}
        self.presets = load_animation_presets()
        self.card_templates = load_card_templates()

    def _template_preset_name(self, card) -> str:
        template_name = (getattr(card, "template", "") or "").strip()
        if not template_name:
            return ""
        template = self.card_templates.get(template_name, {})
        return str(template.get("animation_preset", "") or "").strip()

    def _resolve_preset_name(self, card) -> str:
        explicit = (getattr(card, "_animation_preset", "") or "").strip()
        if explicit:
            return explicit
        attr = (getattr(card, "animation_preset", "") or "").strip()
        if attr:
            return attr
        template_preset = self._template_preset_name(card)
        if template_preset:
            return template_preset

        if card.__class__.__name__ == "TitleCard":
            return str(
                self.config.get("title_card", {}).get("animation_preset", "soft_fade")
            )

        layer = getattr(card, "layer", "structure")
        infocard_cfg = self.config.get("infocard", {})
        if layer == "trigger":
            return str(infocard_cfg.get("trigger_animation_preset", "pop_bounce"))
        return str(infocard_cfg.get("structure_animation_preset", "directional_slide"))

    def _resolve_preset(self, card) -> dict:
        name = self._resolve_preset_name(card)
        return dict(self.presets.get(name, {}))

    def _resolve_animation_type(self, card) -> str:
        preset = self._resolve_preset(card)
        return str(preset.get("animation") or getattr(card, "_animation", "fade"))

    def _resolve_fade_in(self, card) -> float:
        preset = self._resolve_preset(card)
        explicit = getattr(card, "_fade_in", None)
        if explicit is not None and explicit != 0.3:
            return float(explicit)
        return float(preset.get("fade_in", explicit if explicit is not None else 0.3))

    def _resolve_fade_out(self, card) -> float:
        preset = self._resolve_preset(card)
        explicit = getattr(card, "_fade_out", None)
        if explicit is not None and explicit != 0.2:
            return float(explicit)
        return float(preset.get("fade_out", explicit if explicit is not None else 0.2))

    def _resolve_offset(self, card, axis: str, default: int) -> int:
        preset = self._resolve_preset(card)
        offset_cfg = preset.get("offset", {})
        return int(offset_cfg.get(axis, default))

    def _resolve_easing(self, card, phase: str) -> str:
        preset = self._resolve_preset(card)
        key = "easing_in" if phase == "in" else "easing_out"
        return str(preset.get(key, "ease_out" if phase == "in" else "ease_in"))

    def get_alpha(self, card, current_time: float) -> float:
        """返回当前时刻该卡片的 alpha 系数 [0.0, 1.0]"""
        start    = card.start_time
        end      = card.end_time
        fade_in  = self._resolve_fade_in(card)
        fade_out = self._resolve_fade_out(card)

        if current_time < start or current_time > end:
            return 0.0

        elapsed   = current_time - start
        remaining = end - current_time

        if elapsed < fade_in and fade_in > 0:
            return self._apply_easing(self._resolve_easing(card, "in"), elapsed / fade_in)
        if remaining < fade_out and fade_out > 0:
            return self._apply_easing(self._resolve_easing(card, "out"), remaining / fade_out)
        return 1.0

    def get_x_offset(self, card, current_time: float, side: str = "right") -> int:
        """
        返回 x 轴像素偏移（slide 动画）。
        side: 卡片当前所在侧（right/left），决定滑入方向。
        """
        anim = self._resolve_animation_type(card)
        if anim != "slide":
            return 0

        start   = card.start_time
        fade_in = self._resolve_fade_in(card)
        elapsed = current_time - start

        if elapsed <= 0:
            distance = self._resolve_offset(card, "x", 320)
            return distance if side == "right" else -distance
        if fade_in <= 0 or elapsed >= fade_in:
            return 0

        progress   = self._apply_easing(self._resolve_easing(card, "in"), elapsed / fade_in)
        max_offset = self._resolve_offset(card, "x", 320)
        # 右侧卡片：从右向左滑入（offset 从 +320 → 0）
        # 左侧卡片：从左向右滑入（offset 从 -320 → 0）
        direction = 1 if side == "right" else -1
        return int(max_offset * direction * (1.0 - progress))

    def get_y_offset(self, card, current_time: float) -> int:
        """返回 y 轴像素偏移（pop 动画：从下向上弹出）"""
        anim = self._resolve_animation_type(card)
        if anim != "pop":
            return 0

        start   = card.start_time
        fade_in = self._resolve_fade_in(card)
        elapsed = current_time - start

        if elapsed <= 0:
            return self._resolve_offset(card, "y", 50)
        if fade_in <= 0 or elapsed >= fade_in:
            return 0

        progress = self._apply_easing(self._resolve_easing(card, "in"), elapsed / fade_in)
        max_offset = self._resolve_offset(card, "y", 50)
        return int(max_offset * (1.0 - progress))

    # ── stagger_list：列表项逐条延迟 alpha ──────────────────────────────────

    def get_item_alpha(self, card, item_index: int, current_time: float) -> float:
        """
        stagger_list 动效下，返回第 item_index 项的实际 alpha。
        非 stagger_list 时直接返回整卡 alpha（行为与旧版一致）。
        """
        preset = self._resolve_preset(card)
        if str(preset.get("name", "")) != "stagger_list":
            return self.get_alpha(card, current_time)

        card_alpha = self.get_alpha(card, current_time)
        if card_alpha <= 0.0:
            return 0.0

        stagger_delay = float(preset.get("stagger_delay", 0.13))
        item_fade_in  = float(preset.get("item_fade_in",  0.18))
        item_start    = card.start_time + item_index * stagger_delay
        item_elapsed  = max(0.0, current_time - item_start)

        if item_elapsed <= 0.0:
            return 0.0
        item_progress = min(1.0, item_elapsed / item_fade_in) if item_fade_in > 0 else 1.0
        item_alpha    = self._ease_out(item_progress)

        # 受整卡 fade-out 约束
        return item_alpha * card_alpha

    # ── number_roll：数字滚动当前显示值 ─────────────────────────────────────

    def get_rolled_stat(self, card, stat_text: str, current_time: float) -> str:
        """
        number_roll 动效下，返回当前帧应显示的数字字符串（0 → 目标值滚动）。
        无法解析数字、或非 number_roll preset 时原样返回 stat_text。
        """
        preset = self._resolve_preset(card)
        if str(preset.get("name", "")) != "number_roll":
            return stat_text

        roll_duration = float(preset.get("roll_duration", 0.9))
        elapsed       = max(0.0, current_time - card.start_time)
        progress      = min(1.0, elapsed / roll_duration) if roll_duration > 0 else 1.0
        eased         = self._ease_out(progress)

        return self._interpolate_stat_text(stat_text, eased)

    @staticmethod
    def _interpolate_stat_text(text: str, progress: float) -> str:
        """
        从文本中提取前缀数字，按 progress 插值，重新拼回原格式。
        支持：整数、小数、含单位（亿/万/千/%/+/-）。
        例：
          "3亿+"   progress=0.5 → "2亿+"
          "75%"    progress=0.6 → "45%"
          "1,234"  progress=0.5 → "617"
          "Top 10" → 无法解析 → "Top 10"（原样）
        """
        import re
        text = (text or "").strip()

        # 匹配开头的数字部分（含小数点和逗号分隔符）
        m = re.match(r"^([\d,]+\.?\d*)(.*)", text)
        if not m:
            return text

        num_str = m.group(1).replace(",", "")
        suffix  = m.group(2)

        try:
            target = float(num_str)
        except ValueError:
            return text

        current = target * progress
        if target == int(target):
            # 整数目标 → 显示整数
            rolled = str(int(round(current)))
        else:
            # 保留小数位数与原始一致
            decimals = len(num_str.split(".")[1]) if "." in num_str else 0
            rolled = f"{current:.{decimals}f}"

        return rolled + suffix

    # ── scan_highlight：逐词扫光 alpha ──────────────────────────────────────

    def get_scan_char_alpha(
        self,
        card,
        char_position: float,   # 该字符在文本中的归一化位置 [0.0, 1.0]
        current_time: float,
    ) -> float:
        """
        scan_highlight 动效下，返回某个字符位置的 alpha 系数 [0.0, 1.0]。

        char_position: 该字符中心在整行文字中的相对位置，0=行首，1=行尾。
        非 scan_highlight preset 时返回整卡 alpha（兼容旧逻辑）。

        扫光策略：
        - 扫光中心位置 = elapsed / scan_duration（0 → 1 线性扫过）
        - 字符与扫光中心的距离决定亮度，距离 < scan_width/2 时全亮
        - 扫完一遍后（elapsed >= scan_duration），若 scan_repeat=false 则全亮
        """
        preset = self._resolve_preset(card)
        if str(preset.get("name", "")) != "scan_highlight":
            return self.get_alpha(card, current_time)

        card_alpha = self.get_alpha(card, current_time)
        if card_alpha <= 0.0:
            return 0.0

        scan_duration  = float(preset.get("scan_duration",  0.90))
        scan_width     = float(preset.get("scan_width",     0.35))
        scan_peak      = float(preset.get("scan_peak_alpha", 1.0))
        scan_base      = float(preset.get("scan_base_alpha", 0.55))
        scan_repeat    = bool(preset.get("scan_repeat",     False))

        elapsed = max(0.0, current_time - card.start_time)

        # 扫光完成后：全亮或循环
        if elapsed >= scan_duration:
            if scan_repeat:
                elapsed = elapsed % scan_duration
            else:
                return card_alpha * scan_peak

        scan_center = elapsed / scan_duration if scan_duration > 0 else 1.0
        dist = abs(char_position - scan_center)
        half_w = scan_width / 2.0

        if dist <= half_w:
            # 在扫光窗口内：线性插值到峰值
            local = 1.0 - (dist / half_w)
            char_alpha = scan_base + (scan_peak - scan_base) * local
        else:
            char_alpha = scan_base

        return char_alpha * card_alpha

    # ── mask_reveal：卡片擦入进度 [0.0, 1.0] ───────────────────────────────

    def get_mask_reveal_progress(self, card, current_time: float) -> float:
        """
        mask_reveal 动效下，返回卡片当前擦入进度 [0.0, 1.0]。
        0.0 = 完全遮住（不可见），1.0 = 完全显示。
        非 mask_reveal preset 时返回 1.0（不裁剪）。
        调用方可据此裁剪卡片宽度：visible_w = int(card_w * progress)。
        """
        preset = self._resolve_preset(card)
        if str(preset.get("name", "")) != "mask_reveal":
            return 1.0

        fade_in  = self._resolve_fade_in(card)
        elapsed  = max(0.0, current_time - card.start_time)

        if elapsed <= 0:
            return 0.0
        if fade_in <= 0 or elapsed >= fade_in:
            return 1.0

        raw  = elapsed / fade_in
        ease = str(preset.get("reveal_ease", "ease_out"))
        return self._apply_easing(ease, raw)

    # ── quote_build：正文延迟淡入 alpha ─────────────────────────────────────

    def get_quote_body_alpha(self, card, current_time: float) -> float:
        """
        quote_build 动效下，返回正文部分的 alpha [0.0, 1.0]。
        正文在卡片出现后延迟 body_delay 秒才开始淡入。
        非 quote_build preset 时返回整卡 alpha（行为与旧版一致）。
        """
        preset = self._resolve_preset(card)
        if str(preset.get("name", "")) != "quote_build":
            # 降级：返回整卡 alpha
            return self.get_alpha(card, current_time)

        body_delay   = float(preset.get("body_delay",   0.30))
        body_fade_in = float(preset.get("body_fade_in", 0.28))

        card_alpha   = self.get_alpha(card, current_time)
        if card_alpha <= 0.0:
            return 0.0

        body_start = card.start_time + body_delay
        elapsed    = max(0.0, current_time - body_start)

        if elapsed <= 0:
            return 0.0
        if body_fade_in <= 0 or elapsed >= body_fade_in:
            return card_alpha

        raw = elapsed / body_fade_in
        return self._ease_out(raw) * card_alpha

    # ── 字幕 alpha ──────────────────────────────────────────────────────────

    def get_subtitle_alpha(
        self,
        current_text: str,
        prev_text: str,
        time_since_change: float,
        fade_duration: float = 0.15,
    ) -> float:
        """字幕切换时的淡入 alpha"""
        if not current_text:
            return 0.0
        if time_since_change < fade_duration:
            return self._ease_out(time_since_change / fade_duration)
        return 1.0

    # ── Easing ──────────────────────────────────────────────────────────────

    @staticmethod
    def _ease_out(t: float) -> float:
        """ease-out：快进慢出（进入感）"""
        return 1.0 - (1.0 - t) ** 2

    @staticmethod
    def _ease_in(t: float) -> float:
        """ease-in：慢进快出（消失感）"""
        return t ** 2

    @staticmethod
    def _ease_out_back(t: float) -> float:
        """带一点回弹的入场 easing，用于 trigger/pop 更有弹性。"""
        c1 = 1.70158
        c3 = c1 + 1
        return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2

    def _apply_easing(self, easing: str, t: float) -> float:
        t = max(0.0, min(1.0, t))
        if easing == "ease_in":
            return self._ease_in(t)
        if easing == "ease_out_back":
            return self._ease_out_back(t)
        return self._ease_out(t)
