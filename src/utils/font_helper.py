"""
字体加载工具 - 支持中英文混排双字体策略
CJK字符使用 PingFang / Songti 等
ASCII/Latin 字符使用 Helvetica / Georgia / Menlo 等
"""
import os
from pathlib import Path
from PIL import ImageFont, ImageDraw

# ---- 拉丁字体候选（按家族）----
LATIN_FONT_FAMILIES = {
    "sans": [
        # macOS
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNS.ttf",
        "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Avenir.ttc",
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        # Windows
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibri.ttf",
    ],
    "serif": [
        "/System/Library/Fonts/NewYork.ttf",
        "/System/Library/Fonts/Times.ttc",
        "/System/Library/Fonts/Supplemental/Georgia.ttf",
        "/System/Library/Fonts/Palatino.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "C:/Windows/Fonts/times.ttf",
        "C:/Windows/Fonts/georgia.ttf",
    ],
    "mono": [
        "/System/Library/Fonts/Menlo.ttc",
        "/System/Library/Fonts/SFNSMono.ttf",
        "/System/Library/Fonts/Monaco.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "C:/Windows/Fonts/consola.ttf",
    ],
    "rounded": [
        "/System/Library/Fonts/SFNSRounded.ttf",
        "/System/Library/Fonts/Avenir.ttc",
        "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
    "condensed": [
        "/System/Library/Fonts/Avenir Next Condensed.ttc",
        "/System/Library/Fonts/Supplemental/Arial Narrow.ttf",
        "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
    ],
}

# ---- CJK 字体候选（按家族）----
CJK_FONT_FAMILIES = {
    "sans": [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
    ],
    "serif": [
        "/System/Library/Fonts/Supplemental/Songti.ttc",
        "/System/Library/Fonts/ヒラギノ明朝 ProN.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
        "C:/Windows/Fonts/simsun.ttc",
    ],
    "rounded": [
        "/System/Library/Fonts/SFNSRounded.ttf",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/ヒラギノ丸ゴ ProN W4.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    ],
    "mono": [
        "/System/Library/Fonts/Monaco.ttf",
        "/System/Library/Fonts/Menlo.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ],
}

# 项目内置字体目录
ASSET_FONT_DIR = Path(__file__).parent.parent.parent / "assets" / "fonts"


def _find_first(candidates: list[str]) -> str | None:
    # 先查项目内置
    for f in ASSET_FONT_DIR.glob("*.tt*"):
        return str(f)
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def _resolve_family_candidates(family_map: dict[str, list[str]], family: str, fallback: str) -> list[str]:
    if family in family_map:
        return family_map[family]
    return family_map[fallback]


def get_latin_font(size: int, family: str = "sans") -> ImageFont.ImageFont:
    path = _find_first(_resolve_family_candidates(LATIN_FONT_FAMILIES, family, "sans"))
    if path:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    return ImageFont.load_default()


def get_cjk_font(size: int, family: str = "sans") -> ImageFont.ImageFont:
    path = _find_first(_resolve_family_candidates(CJK_FONT_FAMILIES, family, "sans"))
    if path:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    return ImageFont.load_default()


def get_font(size: int, latin_family: str = "sans", cjk_family: str = "sans") -> "DualFont":
    """返回 DualFont 对象，自动按字符选择 CJK/Latin 字体"""
    return DualFont(size, latin_family=latin_family, cjk_family=cjk_family)


def get_text_size(text: str, font) -> tuple[int, int]:
    """获取文字渲染尺寸 (width, height)，兼容 DualFont 和 PIL Font"""
    if isinstance(font, DualFont):
        return font.getsize(text)
    try:
        bbox = font.getbbox(text)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]
    except AttributeError:
        return font.getsize(text)


class DualFont:
    """
    中英文混排字体：对每个字符自动选择 CJK 或 Latin 字体。
    接口模拟 PIL ImageFont，支持 getsize / getbbox。
    """

    def __init__(self, size: int, latin_family: str = "sans", cjk_family: str = "sans"):
        self.size = size
        self.latin_family = latin_family
        self.cjk_family = cjk_family
        self._latin = get_latin_font(size, latin_family)
        self._cjk = get_cjk_font(size, cjk_family)

    def _pick(self, char: str) -> ImageFont.ImageFont:
        """根据字符范围选择字体"""
        cp = ord(char)
        # CJK Unified Ideographs / 扩展块 / 标点
        if (
            0x4E00 <= cp <= 0x9FFF   # CJK 基本区
            or 0x3400 <= cp <= 0x4DBF  # 扩展A
            or 0xF900 <= cp <= 0xFAFF  # 兼容区
            or 0x3000 <= cp <= 0x303F  # CJK 符号和标点
            or 0xFF00 <= cp <= 0xFFEF  # 全角
            or 0x2E80 <= cp <= 0x2EFF  # CJK 部首补充
            or 0x31F0 <= cp <= 0x31FF  # 片假名扩展
        ):
            return self._cjk
        return self._latin

    def getsize(self, text: str) -> tuple[int, int]:
        """计算文本总宽高（逐字符累加宽度，高度取最大）"""
        total_w = 0
        max_h = 0
        for ch in text:
            font = self._pick(ch)
            try:
                bbox = font.getbbox(ch)
                w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
            except AttributeError:
                w, h = font.getsize(ch)
            total_w += w
            max_h = max(max_h, h)
        return total_w, max_h or self.size

    def getbbox(self, text: str) -> tuple[int, int, int, int]:
        w, h = self.getsize(text)
        return (0, 0, w, h)

    def draw_text(
        self,
        draw: ImageDraw.ImageDraw,
        x: int,
        y: int,
        text: str,
        fill: tuple,
    ):
        """逐字符绘制，自动切换字体"""
        cur_x = x
        for ch in text:
            font = self._pick(ch)
            draw.text((cur_x, y), ch, font=font, fill=fill)
            try:
                bbox = font.getbbox(ch)
                cw = bbox[2] - bbox[0]
            except AttributeError:
                cw, _ = font.getsize(ch)
            cur_x += cw
