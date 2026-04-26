"""
人脸检测模块
兼容多版本 MediaPipe，自动选择最优可用方案：
  1. MediaPipe solutions API（< 0.10）
  2. MediaPipe FaceDetector Tasks API（>= 0.10），首次使用自动下载模型（~1 MB）
  3. OpenCV Haar Cascade（内置，无需额外下载）

带平滑滤波防止信息卡位置频繁跳动。
"""
from collections import deque
from pathlib import Path
import numpy as np

_MODEL_DIR = Path(__file__).parent.parent.parent / "assets" / "models"
_FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "face_detector/blaze_face_short_range/float16/1/blaze_face_short_range.tflite"
)
_FACE_MODEL_FILE = _MODEL_DIR / "blaze_face_short_range.tflite"


def _download_model(url: str, dest: Path):
    import urllib.request
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"[FaceTracker] 首次使用，下载人脸模型（约 1 MB）...")
    print(f"  URL : {url}")
    print(f"  保存: {dest}")

    def reporthook(count, block_size, total_size):
        if total_size > 0:
            pct = count * block_size * 100 // total_size
            print(f"\r  下载中... {min(pct, 100)}%", end="", flush=True)

    urllib.request.urlretrieve(url, dest, reporthook)
    print("\n[FaceTracker] ✅ 模型下载完成")


class FaceTracker:
    """
    逐帧检测人脸位置，输出人脸所在侧（"left"/"right"）。
    card_renderer 会将卡片放到对侧。
    """

    def __init__(self, config: dict):
        cfg = config.get("face_detection", {})
        self.enabled      = cfg.get("enabled", True)
        self.confidence   = cfg.get("min_detection_confidence", 0.5)
        self.threshold    = cfg.get("center_threshold", 0.5)
        self.default_side = cfg.get("default_side", "right")
        smooth_frames     = cfg.get("smooth_frames", 15)

        self._history: deque[float] = deque(maxlen=smooth_frames)
        self._backend  = None   # "solutions" | "tasks" | "opencv" | None
        self._detector = None
        self._cv_cascade = None
        self._last_box: tuple = None  # (x, y, w, h) 像素坐标，供美化模块使用

        if self.enabled:
            self._init_detector()

    # ── 初始化 ────────────────────────────────────────────────────────────

    def _init_detector(self):
        # 1. 旧版 solutions API
        try:
            import mediapipe as mp
            fd = mp.solutions.face_detection
            self._detector = fd.FaceDetection(
                min_detection_confidence=self.confidence
            )
            self._backend = "solutions"
            print("[FaceTracker] ✅ MediaPipe FaceDetection（solutions）初始化完成")
            return
        except AttributeError:
            pass   # mediapipe >= 0.10

        # 2. 新版 Tasks API
        try:
            self._init_tasks_api()
            return
        except Exception as e:
            print(f"[FaceTracker] Tasks API 初始化失败: {e}，尝试 OpenCV")

        # 3. OpenCV Haar Cascade 降级
        try:
            import cv2
            cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            self._cv_cascade = cv2.CascadeClassifier(cascade_path)
            if self._cv_cascade.empty():
                raise RuntimeError("cascade 文件加载失败")
            self._backend = "opencv"
            print("[FaceTracker] ✅ OpenCV Haar Cascade 人脸检测已初始化")
            return
        except Exception as e:
            print(f"[FaceTracker] OpenCV 也失败: {e}")

        # 4. 完全禁用
        print("[FaceTracker] ℹ️ 人脸检测已禁用，信息卡使用默认位置")
        self.enabled = False

    def _init_tasks_api(self):
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision

        if not _FACE_MODEL_FILE.exists():
            _download_model(_FACE_MODEL_URL, _FACE_MODEL_FILE)

        base_options = mp_python.BaseOptions(
            model_asset_path=str(_FACE_MODEL_FILE)
        )
        options = vision.FaceDetectorOptions(
            base_options=base_options,
            min_detection_confidence=self.confidence,
            running_mode=vision.RunningMode.IMAGE,
        )
        self._detector = vision.FaceDetector.create_from_options(options)
        self._backend = "tasks"
        print("[FaceTracker] ✅ MediaPipe FaceDetector（Tasks API）初始化完成")

    # ── 帧处理 ────────────────────────────────────────────────────────────

    def process_frame(self, frame_bgr: np.ndarray) -> str:
        """
        Returns:
            "left" 或 "right"（人脸所在侧；card_renderer 放对侧）
        """
        if not self.enabled:
            return self.default_side

        try:
            if self._backend == "solutions":
                self._detect_solutions(frame_bgr)
            elif self._backend == "tasks":
                self._detect_tasks(frame_bgr)
            elif self._backend == "opencv":
                self._detect_opencv(frame_bgr)
        except Exception:
            pass

        if not self._history:
            return self.default_side

        avg_x = sum(self._history) / len(self._history)
        return "left" if avg_x < self.threshold else "right"

    def _detect_solutions(self, frame_bgr: np.ndarray):
        import cv2
        h, w = frame_bgr.shape[:2]
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        results = self._detector.process(frame_rgb)
        if results.detections:
            best = max(results.detections, key=lambda d: d.score[0])
            bbox = best.location_data.relative_bounding_box
            self._history.append(bbox.xmin + bbox.width / 2)
            # 转为像素坐标存 box
            bx = max(0, int(bbox.xmin * w))
            by = max(0, int(bbox.ymin * h))
            bw = min(int(bbox.width * w), w - bx)
            bh = min(int(bbox.height * h), h - by)
            self._last_box = (bx, by, bw, bh)

    def _detect_tasks(self, frame_bgr: np.ndarray):
        import cv2
        import mediapipe as mp
        frame_h, frame_w = frame_bgr.shape[:2]
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)
        result = self._detector.detect(mp_image)
        if result.detections:
            best = max(result.detections, key=lambda d: d.categories[0].score)
            bbox = best.bounding_box
            center_x = (bbox.origin_x + bbox.width / 2) / frame_w
            self._history.append(center_x)
            self._last_box = (bbox.origin_x, bbox.origin_y, bbox.width, bbox.height)

    def _detect_opencv(self, frame_bgr: np.ndarray):
        import cv2
        h, w = frame_bgr.shape[:2]
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        faces = self._cv_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=4,
            minSize=(int(w * 0.05), int(h * 0.05)),
        )
        if len(faces) > 0:
            biggest = max(faces, key=lambda r: r[2] * r[3])
            x, y, fw, fh = biggest
            self._history.append((x + fw / 2) / w)
            self._last_box = (x, y, fw, fh)

    # ── 工具 ─────────────────────────────────────────────────────────────

    def get_face_side(self) -> str:
        if not self._history:
            return self.default_side
        avg_x = sum(self._history) / len(self._history)
        return "left" if avg_x < self.threshold else "right"

    def get_last_box(self) -> tuple:
        """返回最近一次检测到的人脸 (x, y, w, h) 像素坐标，无则返回 None"""
        return self._last_box

    def close(self):
        if self._detector:
            try:
                self._detector.close()
            except Exception:
                pass
