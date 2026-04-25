"""
关键词触发引擎
从字幕段中识别语音指令词，自动触发信息卡切换、进度跳转等动作。

支持的触发词类型：
  - NEXT      : 下一页、切换、继续、下一个
  - PREV      : 上一页、返回、回到上一个
  - HIGHLIGHT : 重点、注意、关键、划重点
  - PAUSE     : 暂停、等一下、停一下
  - JUMP      : 跳到、去到 + 时间/章节

用法：
    engine = TriggerEngine()
    events = engine.scan(subtitle_segments)
    # events: [{"time": 12.3, "action": "NEXT", "text": "下一页"}, ...]
"""
import re
from dataclasses import dataclass, field
from typing import Optional


# ── 触发词规则表 ─────────────────────────────────────────────────────────────
TRIGGER_RULES = {
    "NEXT": [
        r"下一[页张个步]", r"切换", r"继续.*下[面去]", r"接下来",
        r"next", r"翻[页篇]", r"往下", r"下面[我们来看]",
    ],
    "PREV": [
        r"上一[页张个步]", r"返回", r"回到上", r"往回",
        r"previous", r"退回",
    ],
    "HIGHLIGHT": [
        r"重[点要]", r"注意[一下这]?", r"关键[点是]?", r"划重点",
        r"记[住下]", r"核心", r"最重要", r"highlight",
    ],
    "CLEAR": [
        r"消失", r"隐藏", r"清[除空掉]", r"不[要用]显示",
        r"关掉", r"close.*card",
    ],
    "CHAPTER": [
        r"第[一二三四五六七八九十\d]+[章节部分]",
        r"[开进]始第", r"进入.*部分", r"接下来.*讲",
    ],
}


@dataclass
class TriggerEvent:
    time: float               # 触发时间点（秒）
    action: str               # 动作类型：NEXT / PREV / HIGHLIGHT / CLEAR / CHAPTER
    text: str                 # 触发的原始文字片段
    segment_idx: int = 0      # 字幕段索引
    confidence: float = 1.0   # 置信度（0~1）
    meta: dict = field(default_factory=dict)


class TriggerEngine:
    """从字幕中扫描语音指令词，输出触发事件列表"""

    def __init__(self, custom_rules: dict = None, min_gap: float = 2.0):
        """
        Args:
            custom_rules: 自定义触发词字典 {action: [pattern_list]}
            min_gap:      两个相同 action 之间的最小间隔（秒），避免重复触发
        """
        self.rules   = {**TRIGGER_RULES, **(custom_rules or {})}
        self.min_gap = min_gap
        # 预编译正则
        self._compiled = {
            action: [re.compile(p, re.IGNORECASE) for p in patterns]
            for action, patterns in self.rules.items()
        }

    def scan(self, subtitle_segments: list[dict]) -> list[TriggerEvent]:
        """
        扫描全部字幕，返回触发事件列表（按时间排序）。

        Returns:
            List[TriggerEvent]，已按 time 升序排序，已去除同类型的重复触发
        """
        events: list[TriggerEvent] = []

        for idx, seg in enumerate(subtitle_segments):
            text = seg["text"].strip()
            t    = (seg["start"] + seg["end"]) / 2   # 使用段落中间时间点

            for action, patterns in self._compiled.items():
                for pattern in patterns:
                    if pattern.search(text):
                        events.append(TriggerEvent(
                            time=t,
                            action=action,
                            text=text,
                            segment_idx=idx,
                        ))
                        break   # 同一字幕段同一 action 只触发一次

        events.sort(key=lambda e: e.time)

        # 去抖：同类型触发之间至少间隔 min_gap 秒
        filtered: list[TriggerEvent] = []
        last_times: dict[str, float] = {}
        for ev in events:
            last = last_times.get(ev.action, -999)
            if ev.time - last >= self.min_gap:
                filtered.append(ev)
                last_times[ev.action] = ev.time

        return filtered

    def apply_triggers(
        self,
        events: list[TriggerEvent],
        cards: list,
        subtitle_segments: list[dict],
    ) -> list:
        """
        根据触发事件自动调整信息卡时序。
        NEXT 事件会把当前卡的 end_time 调整到触发时刻，
        并把下一张卡的 start_time 调整到触发时刻。

        Args:
            events:            触发事件列表
            cards:             信息卡列表（InfoCard / TitleCard）
            subtitle_segments: 字幕段（用于确认上下文）

        Returns:
            调整后的 cards 列表
        """
        if not events or not cards:
            return cards

        import copy
        cards = copy.deepcopy(cards)
        next_events = [e for e in events if e.action == "NEXT"]

        for i, ev in enumerate(next_events):
            # 找到当前触发时刻前正在显示的卡
            active_cards = [
                (j, c) for j, c in enumerate(cards)
                if c.start_time <= ev.time <= c.end_time
            ]
            if not active_cards:
                continue

            # 结束当前卡
            j, cur_card = active_cards[-1]
            cur_card.end_time = ev.time

            # 开始下一张卡（如果存在）
            if j + 1 < len(cards):
                cards[j + 1].start_time = ev.time
                print(f"[TriggerEngine] NEXT @ {ev.time:.1f}s: 切换到卡片 {j+1} '{cards[j+1].title if hasattr(cards[j+1], 'title') else ''}'")

        return cards

    def print_report(self, events: list[TriggerEvent]):
        """打印触发事件报告"""
        if not events:
            print("[TriggerEngine] 未检测到任何指令词")
            return
        print(f"[TriggerEngine] 检测到 {len(events)} 个触发事件：")
        for ev in events:
            print(f"  [{ev.time:.1f}s] {ev.action:12s} ← 「{ev.text}」")
