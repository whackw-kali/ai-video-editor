"""
手势检测模块 - MediaPipe Hands

两个独立逻辑：
  1. 举手偏移（raise）: 手腕 y < raise_threshold(0.45) → 卡片上移，避开手部
  2. 侧位追踪（side） : 任意手部可见（y < side_threshold=0.85）→ 记录手腕 x，
                        决定新卡片显示在哪侧（跟随手势侧）

分开处理的原因：手在画面中部做手势时 y≈0.5~0.7，不满足 raise_threshold，
但仍需追踪手势侧位以定位信息卡。

兼容性：
  - MediaPipe < 0.10  : solutions.hands 旧版 API
  - MediaPipe >= 0.10 : Tasks API（HandLandmarker），首次使用自动下载模型（~9 MB）
"""
from collections import deque
from pathlib import Path
from typing import Optional, Tuple
import numpy as np

_MODEL_DIR = Path(__file__).parent.parent.parent / "assets" / "models"
_HAND_MODEL_URL  = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
_HAND_MODEL_FILE = _MODEL_DIR / "hand_landmarker.task"

DEFAULT_OFFSET_RATIO = 0.18


def _download_model(url: str, dest: Path):
    import urllib.request
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"[GestureTracker] 首次使用，下载手势模型（约 9 MB）...")

    def reporthook(count, block_size, total_size):
        if total_size > 0:
            pct = count * block_size * 100 // total_size
            print(f"\r  下载中... {min(pct, 100)}%", end="", flush=True)

    urllib.request.urlretrieve(url, dest, reporthook)
    print("\n[GestureTracker] ✅ 模型下载完成")


class GestureTracker:
    """
    检测举手手势：
      - process_frame() → 返回卡片上移像素数（0=不偏移）
      - get_gesture_side() → 返回手势所在侧 "left"/"right"/None
    """

    def __init__(self, config: dict):
        cfg = config.get("gesture_detection", {})
        self.enabled         = cfg.get("enabled", True)
        # 举手偏移阈值：wrist.y < raise_threshold 才触发卡片上移
        self.raise_threshold = cfg.get("raise_threshold", 0.45)
        # 侧位追踪阈值：wrist.y < side_threshold 就记录侧位（更宽松）
        self.side_threshold  = cfg.get("side_threshold", 0.85)
        self.offset_ratio    = cfg.get("offset_ratio", DEFAULT_OFFSET_RATIO)
        smooth_frames        = cfg.get("smooth_frames", 10)
        # 侧位历史用更短的窗口，响应更快（~0.13s vs 原来 ~0.8s）
        side_frames          = cfg.get("side_frames", 6)

        # 举手历史（用于上移偏移判断，需平滑防抖动）
        self._raised_history: deque[bool]            = deque(maxlen=smooth_frames)
        # 侧位历史：任意可见手的 wrist.x（短窗口，响应快）
        self._side_history:   deque[Optional[float]] = deque(maxlen=side_frames)
        self._last_visible_x: Optional[float] = None
        self._missing_side_frames = side_frames

        self._detector    = None
        self._backend     = None   # "solutions" | "tasks" | None
        self.video_height = 720

        if self.enabled:
            self._init_detector()

    # ── 初始化 ────────────────────────────────────────────────────────────

    def _init_detector(self):
        try:
            import mediapipe as mp
            hands_mod = mp.solutions.hands
            self._detector = hands_mod.Hands(
                static_image_mode=False,
                max_num_hands=2,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._backend = "solutions"
            print("[GestureTracker] ✅ MediaPipe Hands（solutions）初始化完成")
            return
        except AttributeError:
            pass

        try:
            self._init_tasks_api()
            return
        except Exception as e:
            print(f"[GestureTracker] Tasks API 初始化失败: {e}")

        print("[GestureTracker] ℹ️ 手势检测已禁用（不影响其他功能）")
        self.enabled = False

    def _init_tasks_api(self):
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        if not _HAND_MODEL_FILE.exists():
            _download_model(_HAND_MODEL_URL, _HAND_MODEL_FILE)

        base_options = mp_python.BaseOptions(
            model_asset_path=str(_HAND_MODEL_FILE)
        )
        options = vision.HandLandmarkerOptions(
            base_options=base_options,
            num_hands=2,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
            running_mode=vision.RunningMode.IMAGE,
        )
        self._detector = vision.HandLandmarker.create_from_options(options)
        self._backend = "tasks"
        print("[GestureTracker] ✅ MediaPipe HandLandmarker（Tasks API）初始化完成")

    # ── 帧处理 ────────────────────────────────────────────────────────────

    def process_frame(self, frame_bgr: np.ndarray) -> int:
        """
        Returns:
            gesture_offset (int): 卡片应上移的像素数（0 = 不偏移）
        同时更新内部侧位历史，供 get_gesture_side() 使用。
        """
        self.video_height = frame_bgr.shape[0]
        if not self.enabled or self._detector is None:
            self._raised_history.append(False)
            self._side_history.append(None)
            self._missing_side_frames += 1
            return 0

        is_raised  = False
        visible_x: Optional[float] = None   # 任意可见手的 wrist x
        try:
            if self._backend == "solutions":
                is_raised, visible_x = self._detect_solutions(frame_bgr)
            elif self._backend == "tasks":
                is_raised, visible_x = self._detect_tasks(frame_bgr)
        except Exception:
            pass

        self._raised_history.append(is_raised)
        # 无论是否"举高"，只要手可见就记录侧位 x
        self._side_history.append(visible_x)
        if visible_x is not None:
            self._last_visible_x = visible_x
            self._missing_side_frames = 0
        else:
            self._missing_side_frames += 1

        raised_count = sum(self._raised_history)
        if raised_count > len(self._raised_history) / 2:
            return int(self.video_height * self.offset_ratio)
        return 0

    def get_gesture_side(self) -> Optional[str]:
        """
        返回当前手势所在侧：
          - "left" / "right"：手部在画面中持续可见，返回手腕偏向的一侧
          - None：未检测到手，退回人脸检测逻辑
        不要求手"举高"，只要手在 side_threshold 以内可见即算。
        """
        # 最近刚检测到手时，优先使用最新一帧结果，减少新卡首帧的滞后感
        if self._last_visible_x is not None and self._missing_side_frames <= 1:
            return "left" if self._last_visible_x < 0.5 else "right"

        xs = [x for x in self._side_history if x is not None]
        # 至少 1/3 帧检测到手即可（短窗口 + 低阈值 = 响应快）
        if len(xs) < max(1, len(self._side_history) // 3):
            return None
        avg_x = sum(xs) / len(xs)
        return "left" if avg_x < 0.5 else "right"

    # ── 内部检测 ─────────────────────────────────────────────────────────

    def _detect_solutions(self, frame_bgr: np.ndarray) -> Tuple[bool, Optional[float]]:
        """
        Returns:
            (is_raised, visible_x)
            is_raised : wrist.y < raise_threshold
            visible_x : wrist.x（只要手在 side_threshold 内就返回，否则 None）
        """
        import cv2
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        results = self._detector.process(frame_rgb)
        if not results.multi_hand_landmarks:
            return False, None

        # 优先选举得最高的手（最小 y 值）
        best = min(
            results.multi_hand_landmarks,
            key=lambda h: h.landmark[0].y,
        )
        wrist = best.landmark[0]   # WRIST

        is_raised  = wrist.y < self.raise_threshold
        visible_x  = wrist.x if wrist.y < self.side_threshold else None
        return is_raised, visible_x

    def _detect_tasks(self, frame_bgr: np.ndarray) -> Tuple[bool, Optional[float]]:
        """
        Returns:
            (is_raised, visible_x)
        """
        import cv2
        import mediapipe as mp
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image  = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
        result    = self._detector.detect(mp_image)
        if not result.hand_landmarks:
            return False, None

        # 优先选举得最高的手
        best  = min(result.hand_landmarks, key=lambda h: h[0].y)
        wrist = best[0]   # landmark[0] = WRIST

        is_raised = wrist.y < self.raise_threshold
        visible_x = wrist.x if wrist.y < self.side_threshold else None
        return is_raised, visible_x

    # ── 清理 ─────────────────────────────────────────────────────────────

    def close(self):
        if self._detector:
            try:
                self._detector.close()
            except Exception:
                pass
