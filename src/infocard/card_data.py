"""信息卡数据结构定义"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class InfoCard:
    """右侧/左侧小信息卡（带标题+描述）"""
    title: str                          # 主标题，如 "第一层：字幕节奏"
    subtitle: str = ""                  # 描述，如 "精准贴合讲述内容"
    label: str = ""                     # 顶部小标签，如 "NEXT"
    start_time: float = 0.0             # 显示开始时间（秒）
    end_time: float = float("inf")      # 显示结束时间（秒）
    highlight_words: list[str] = field(default_factory=list)  # 标题内高亮词
    side: Optional[str] = None          # "left"/"right"/None=自动由人脸检测决定


@dataclass
class TitleCard:
    """左侧大标题卡（全高型，类似截图1/3的样式）"""
    big_title: str                      # 超大主标题（多行用 \n 分隔）
    highlight_words: list[str] = field(default_factory=list)  # 主标题高亮词
    label: str = ""                     # 顶部标签，如 "Tutorial starts here"
    description: str = ""              # 主标题下方描述文字
    start_time: float = 0.0
    end_time: float = float("inf")
    side: str = "left"                  # 大标题卡默认在左侧
