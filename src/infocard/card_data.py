"""信息卡数据结构定义"""
from dataclasses import dataclass, field
from typing import Optional


# 支持的主题风格（AI 自动识别）
THEMES = ("default", "tech", "tutorial", "inspirational",
          "emotional", "celebration", "business")

# 卡片样式
# list     : 要点列表（默认），标题 + ·圆点列表，累积时带 ①②③
# quote    : 引言/金句卡，大号引用文字 + 左侧竖线 + 来源署名
# stats    : 数据卡，超大数字/指标 + 说明文字，视觉冲击强
# highlight: 重点提示卡，粗左边框 + 标题 + 简洁要点（无项目符号）
# steps    : 步骤卡，圆形序号 + 竖连接线，强调流程感
STYLES = ("list", "quote", "stats", "highlight", "steps")

# 进场动画
# fade       : 淡入淡出（默认）
# slide      : 从卡片所在侧滑入（右侧卡从右进，左侧卡从左进）
# pop        : 从下方弹出
ANIMATIONS = ("fade", "slide", "pop")

# 卡片层级
# structure : 结构卡 — 覆盖视频段落主题，持续显示，内容是"这段在讲什么"
# trigger   : 触发卡 — 字幕关键词驱动，短暂弹出（~6秒），补充具体实体细节
LAYERS = ("structure", "trigger")


@dataclass
class InfoCard:
    """右侧/左侧小信息卡（多样式）"""
    title: str                           # 主标题 / quote 为引言正文 / stats 为指标名
    subtitle: str = ""                   # 副标题（quote 样式用作署名/来源）
    label: str = ""                      # 顶部小标签
    items: list[str] = field(default_factory=list)
    # stats 样式：items[0]=大数字，items[1]=补充说明
    # steps 样式：items 为步骤列表
    start_time: float = 0.0
    end_time: float = float("inf")
    highlight_words: list[str] = field(default_factory=list)
    side: Optional[str] = None
    theme: str = "default"
    style: str = "list"                  # list/quote/stats/highlight/steps
    template: str = ""                   # 模板名（优先于 style 的细节视觉配置）
    animation: str = "fade"              # fade/slide/pop
    animation_preset: str = ""           # 动效 preset 名（优先于 animation 的细节参数）
    layer: str = "structure"             # structure / trigger
    trigger_keyword: str = ""            # 触发该卡的关键词（trigger 层专用）
    trigger_aliases: list[str] = field(default_factory=list)


@dataclass
class TitleCard:
    """左侧大标题卡（全高型）"""
    big_title: str
    highlight_words: list[str] = field(default_factory=list)
    label: str = ""
    description: str = ""
    start_time: float = 0.0
    end_time: float = float("inf")
    side: str = "left"
    theme: str = "default"
    animation: str = "fade"              # fade/slide/pop
    animation_preset: str = ""           # 动效 preset 名
