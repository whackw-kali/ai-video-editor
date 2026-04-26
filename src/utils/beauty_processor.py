"""
视频美化处理模块
- 人物磨皮：双边滤波 + 亮肤（仿微信美颜效果）
- 背景光线：CLAHE 自适应对比度增强
- 色温暖化：红/绿通道微增，蓝通道微减，营造自然暖光
- 羽化混合：人脸区域边缘渐变，避免生硬接缝
"""
import cv2
import numpy as np
from typing import Optional, Tuple


class BeautyProcessor:
    """
    用法：
        bp = BeautyProcessor(config)
        frame = bp.process(frame, face_box=(x, y, w, h))  # face_box 可为 None
    """

    def __init__(self, config: dict):
        cfg = config.get("beauty", {})
        self.enabled        = cfg.get("enabled", True)
        # 磨皮强度 0~1（0=不磨皮，1=最强）
        self.smooth         = float(cfg.get("smooth_strength", 0.65))
        # 亮肤强度 0~1（人脸区域提亮幅度）
        self.brighten       = float(cfg.get("brighten_strength", 0.30))
        # 背景光线增强 0~1
        self.bg_strength    = float(cfg.get("bg_strength", 0.55))
        # 色温暖化强度 0~1（0=不调，1=暖色最大）
        self.warmth         = float(cfg.get("warmth", 0.18))
        # 背景增强开关
        self.bg_enhance     = cfg.get("bg_enhance", True)
        # 预构建 CLAHE（复用，避免每帧重建）
        self._clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

    # ── 主入口 ────────────────────────────────────────────────────────────

    def process(
        self,
        frame: np.ndarray,
        face_box: Optional[Tuple[int, int, int, int]] = None,
    ) -> np.ndarray:
        """
        Args:
            frame:    BGR 格式 numpy 数组
            face_box: (x, y, w, h) 人脸像素坐标，None 表示未检测到人脸

        Returns:
            处理后的 BGR 帧
        """
        if not self.enabled:
            return frame

        result = frame.copy()

        # 1. 背景光线增强（CLAHE）
        if self.bg_enhance and self.bg_strength > 0:
            result = self._enhance_lighting(result)

        # 2. 色温暖化（全图微调，营造暖光感）
        if self.warmth > 0:
            result = self._apply_warmth(result)

        # 3. 人脸美化（仅人脸区域：磨皮 + 提亮）
        if face_box is not None and self.smooth > 0:
            result = self._beautify_face(result, face_box)

        return result

    # ── 背景光线增强 ──────────────────────────────────────────────────────

    def _enhance_lighting(self, frame: np.ndarray) -> np.ndarray:
        """CLAHE 自适应对比度增强，改善曝光不均/暗部细节"""
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        l_ch = lab[:, :, 0]
        enhanced_l = self._clahe.apply(l_ch)
        # 按强度混合，避免过于锐利
        lab[:, :, 0] = cv2.addWeighted(
            l_ch, 1.0 - self.bg_strength,
            enhanced_l, self.bg_strength,
            0,
        )
        return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

    # ── 色温暖化 ──────────────────────────────────────────────────────────

    def _apply_warmth(self, frame: np.ndarray) -> np.ndarray:
        """微调色温：红通道 +，蓝通道 -，绿通道微增，模拟暖光/黄昏感"""
        w = self.warmth
        lut_r = np.clip(np.arange(256) * (1 + w * 0.25), 0, 255).astype(np.uint8)
        lut_g = np.clip(np.arange(256) * (1 + w * 0.08), 0, 255).astype(np.uint8)
        lut_b = np.clip(np.arange(256) * (1 - w * 0.12), 0, 255).astype(np.uint8)
        b, g, r = cv2.split(frame)
        return cv2.merge([
            cv2.LUT(b, lut_b),
            cv2.LUT(g, lut_g),
            cv2.LUT(r, lut_r),
        ])

    # ── 人脸美化 ──────────────────────────────────────────────────────────

    def _beautify_face(
        self,
        frame: np.ndarray,
        face_box: Tuple[int, int, int, int],
    ) -> np.ndarray:
        """
        双边滤波磨皮 + 亮肤，羽化边缘融合，不影响背景。
        """
        fx, fy, fw, fh = face_box
        h_frame, w_frame = frame.shape[:2]

        if fw <= 0 or fh <= 0:
            return frame

        # 扩展人脸区域 30%（包含颈部/发际线，融合更自然）
        pad_x = int(fw * 0.30)
        pad_y = int(fh * 0.30)
        x1 = max(0, fx - pad_x)
        y1 = max(0, fy - pad_y)
        x2 = min(w_frame, fx + fw + pad_x)
        y2 = min(h_frame, fy + fh + pad_y)

        face_roi = frame[y1:y2, x1:x2].copy()
        if face_roi.size == 0:
            return frame

        rh, rw = face_roi.shape[:2]

        # ── 双边滤波（磨皮保边）────────────────────────────────────────
        # d=9 sigmaColor=75 sigmaSpace=75 → 平滑皮肤纹理，保留眼眉轮廓
        smooth = cv2.bilateralFilter(face_roi, 9, 75, 75)

        # ── 提亮（亮肤）──────────────────────────────────────────────
        beta = int(20 * self.brighten)   # 最大提亮约 +20 灰度值
        brightened = cv2.convertScaleAbs(smooth, alpha=1.0, beta=beta)

        # ── 混合磨皮 + 原图 ───────────────────────────────────────────
        beautified = cv2.addWeighted(
            face_roi, 1.0 - self.smooth,
            brightened, self.smooth,
            0,
        )

        # ── 羽化遮罩（边缘渐变，防止接缝生硬）────────────────────────
        mask = self._feather_mask(rh, rw, pad_y, pad_x)

        # 三通道融合
        mask3 = np.stack([mask, mask, mask], axis=2)
        blended = (beautified.astype(np.float32) * mask3
                   + face_roi.astype(np.float32) * (1.0 - mask3))
        frame[y1:y2, x1:x2] = blended.astype(np.uint8)

        return frame

    # ── 羽化遮罩 ─────────────────────────────────────────────────────────

    @staticmethod
    def _feather_mask(h: int, w: int, pad_y: int, pad_x: int) -> np.ndarray:
        """生成中心=1、四边渐变到0的柔和遮罩"""
        mask = np.ones((h, w), dtype=np.float32)
        fy = min(pad_y, h // 3)
        fx = min(pad_x, w // 3)
        if fy > 0:
            ramp = np.linspace(0, 1, fy, dtype=np.float32)
            for i in range(fy):
                mask[i, :]       = np.minimum(mask[i, :], ramp[i])
                mask[h - 1 - i, :] = np.minimum(mask[h - 1 - i, :], ramp[i])
        if fx > 0:
            ramp = np.linspace(0, 1, fx, dtype=np.float32)
            for j in range(fx):
                mask[:, j]         = np.minimum(mask[:, j], ramp[j])
                mask[:, w - 1 - j] = np.minimum(mask[:, w - 1 - j], ramp[j])
        return mask
