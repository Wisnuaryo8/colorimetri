"""Region-of-interest statistics on an RGB frame."""
from __future__ import annotations

import numpy as np

Roi = tuple[int, int, int, int]  # x, y, w, h in pixels of the main stream


def check_roi(roi: Roi, width: int, height: int) -> None:
    x, y, w, h = roi
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > width or y + h > height:
        raise ValueError("ROI outside the image")


def crop(frame_rgb: np.ndarray, roi: Roi) -> np.ndarray:
    H, W = frame_rgb.shape[:2]
    check_roi(roi, W, H)
    x, y, w, h = roi
    return frame_rgb[y:y + h, x:x + w]


def roi_stats(frame_rgb: np.ndarray, roi: Roi) -> dict:
    """frame_rgb: uint8 H x W x 3 in R, G, B order. roi: (x, y, w, h)."""
    if frame_rgb.ndim != 3 or frame_rgb.shape[2] != 3:
        raise ValueError("Expected an H x W x 3 RGB frame")
    px = crop(frame_rgb, roi).reshape(-1, 3)
    return {
        "mean": px.mean(axis=0),                    # [R, G, B] as float, never rounded
        "sd": px.std(axis=0),                       # uniformity inside the ROI
        "saturated": float((px >= 254).any(axis=1).mean()),
        "dark": float((px <= 1).any(axis=1).mean()),
    }


def histogram(frame_rgb: np.ndarray, roi: Roi, bins: int = 64) -> np.ndarray:
    """Per-channel histogram of the ROI, shape (3, bins), counts as int."""
    px = crop(frame_rgb, roi).reshape(-1, 3)
    edges = np.linspace(0, 256, bins + 1)
    return np.stack([np.histogram(px[:, c], bins=edges)[0] for c in range(3)])


def sharpness(frame_rgb: np.ndarray, roi: Roi) -> float:
    """Focus score: variance of a 4-neighbour Laplacian on the green channel."""
    g = crop(frame_rgb, roi)[:, :, 1].astype(np.float32)
    if g.shape[0] < 3 or g.shape[1] < 3:
        return 0.0
    lap = (g[1:-1, :-2] + g[1:-1, 2:] + g[:-2, 1:-1] + g[2:, 1:-1] - 4 * g[1:-1, 1:-1])
    return float(lap.var())
