"""
手势检测模块 - MediaPipe Hands
检测举手动作，触发信息卡向上偏移，避开手部区域。

举手判定逻辑：
  - 手腕（WRIST）的 y 坐标 < 画面高度 * raise_threshold → 视为举手

兼容性：
  - MediaPipe < 0.10  : solutions.hands 旧版 API
  - MediaPipe >= 0.10 : Tasks API（HandLandmarker），首次使用自动下载模型文件（~9 MB）
"""
from collections import deque
from pathlib import Path
import numpy as np

# 模型缓存目录（项目根 assets/models/）
_MODEL_DIR = Path(__file__).parent.parent.parent / "assets" / "models"
_HAND_MODEL_URL  = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
_HAND_MODEL_FILE = _MODEL_DIR / "hand_landmarker.task"

DEFAULT_OFFSET_RATIO = 0.18


def _download_model(url: str, dest: Path):
    """下载模型文件，带进度提示"""
    import urllib.request
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"[GestureTracker] 首次使用，下载手势模型（约 9 MB）...")
    print(f"  URL : {url}")
    print(f"  保存: {dest}")

    def reporthook(count, block_size, total_size):
        if total_size > 0:
            pct = count * block_size * 100 // total_size
            print(f"\r  下载中... {min(pct, 100)}%", end="", flush=True)

    urllib.request.urlretrieve(url, dest, reporthook)
    print("\n[GestureTracker] ✅ 模型下载完成")


class GestureTracker:
    """检测举手手势，输出信息卡应上移的像素数"""

    def __init__(self, config: dict):
        cfg = config.get("gesture_detection", {})
        self.enabled         = cfg.get("enabled", True)
        self.raise_threshold = cfg.get("raise_threshold", 0.45)
        self.offset_ratio    = cfg.get("offset_ratio", DEFAULT_OFFSET_RATIO)
        smooth_frames        = cfg.get("smooth_frames", 10)

        self._raised_history: deque[bool] = deque(maxlen=smooth_frames)
        self._detector   = None
        self._backend    = None   # "solutions" | "tasks" | None
        self.video_height = 720

        if self.enabled:
            self._init_detector()

    # ── 初始化 ────────────────────────────────────────────────────────────

    def _init_detector(self):
        # 1. 尝试旧版 solutions API（mediapipe < 0.10）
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
            pass   # mediapipe >= 0.10，solutions 已移除

        # 2. 尝试新版 Tasks API（mediapipe >= 0.10）
        try:
            self._init_tasks_api()
            return
        except Exception as e:
            print(f"[GestureTracker] Tasks API 初始化失败: {e}")

        # 3. 完全降级
        print("[GestureTracker] ℹ️ 手势检测已禁用（不影响其他功能）")
        self.enabled = False

    def _init_tasks_api(self):
        """使用 MediaPipe Tasks API（0.10+）初始化手势检测"""
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        # 确保模型文件存在，不存在则下载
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
        检测当前帧中是否有举手动作。

        Returns:
            gesture_offset (int): 信息卡应上移的像素数（0 = 不偏移）
        """
        self.video_height = frame_bgr.shape[0]
        if not self.enabled or self._detector is None:
            return 0

        is_raised = False
        try:
            if self._backend == "solutions":
                is_raised = self._detect_solutions(frame_bgr)
            elif self._backend == "tasks":
                is_raised = self._detect_tasks(frame_bgr)
        except Exception:
            pass

        self._raised_history.append(is_raised)
        raised_count = sum(self._raised_history)
        if raised_count > len(self._raised_history) / 2:
            return int(self.video_height * self.offset_ratio)
        return 0

    def _detect_solutions(self, frame_bgr: np.ndarray) -> bool:
        import cv2
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        results = self._detector.process(frame_rgb)
        if results.multi_hand_landmarks:
            for hand_lms in results.multi_hand_landmarks:
                if hand_lms.landmark[0].y < self.raise_threshold:   # WRIST
                    return True
        return False

    def _detect_tasks(self, frame_bgr: np.ndarray) -> bool:
        import cv2
        import mediapipe as mp
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=frame_rgb,
        )
        result = self._detector.detect(mp_image)
        if result.hand_landmarks:
            for hand_lms in result.hand_landmarks:
                # landmark[0] = WRIST，坐标已归一化
                if hand_lms[0].y < self.raise_threshold:
                    return True
        return False

    # ── 清理 ─────────────────────────────────────────────────────────────

    def close(self):
        if self._detector:
            try:
                self._detector.close()
            except Exception:
                pass
