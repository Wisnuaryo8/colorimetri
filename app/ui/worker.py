"""Background threads. The GUI thread never waits on the camera."""
from __future__ import annotations

import time
import traceback

import numpy as np

from app.core import qc, roi
from app.hardware.base import CameraError
from app.ui.qt import QtCore, QtGui, Signal


class Task(QtCore.QThread):
    """Run fn(*args, progress=callback) once in a thread."""
    progress = Signal(int, int)
    done = Signal(object)
    failed = Signal(str, str)   # kind, message

    def __init__(self, fn, *args, with_progress: bool = True):
        super().__init__()
        self.fn, self.args, self.with_progress = fn, args, with_progress

    def run(self):
        try:
            if self.with_progress:
                result = self.fn(*self.args, progress=lambda i, n: self.progress.emit(i, n))
            else:
                result = self.fn(*self.args)
            self.done.emit(result)
        except CameraError as exc:
            self.failed.emit("camera", str(exc))
        except Exception as exc:  # shown to the user, logged to stderr
            traceback.print_exc()
            self.failed.emit("error", str(exc) or exc.__class__.__name__)


def to_qimage(rgb: np.ndarray, max_w: int = 640) -> QtGui.QImage:
    step = max(1, int(np.ceil(rgb.shape[1] / max_w)))
    small = np.ascontiguousarray(rgb[::step, ::step])
    h, w, _ = small.shape
    return QtGui.QImage(small.data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy()


class PreviewLoop(QtCore.QThread):
    """Grabs a frame every poll interval for the preview and the lamp/cuvette checks."""
    frame = Signal(object, object)   # QImage, stats dict
    camera_lost = Signal(str)

    def __init__(self, ctx, params: dict):
        super().__init__()
        self.ctx = ctx
        self.params = params
        self.poll = float(ctx.cfg["stabilization"].get("poll_s", 0.5))
        self._stop = False
        self.paused = False

    def stop(self) -> None:
        self._stop = True
        self.wait(3000)

    def run(self):
        while not self._stop:
            if self.paused:
                time.sleep(0.05)
                continue
            t0 = time.monotonic()
            try:
                img, meta = self.ctx.rig.grab(1)[0]
            except CameraError as exc:
                self.camera_lost.emit(str(exc))
                return
            p = self.params
            stats = {"t": self.ctx.clock.mono(), "meta": meta,
                     "size": (img.shape[1], img.shape[0])}
            try:
                stats["sample"] = roi.roi_stats(img, tuple(p["roi_sample"]))
                stats["reference"] = roi.roi_stats(img, tuple(p["roi_reference"]))
            except ValueError:
                stats["roi_error"] = True
            stats["meta_ok"] = qc.metadata_ok(float(meta.get("ExposureTime", 0)),
                                              float(meta.get("AnalogueGain", 0)), p,
                                              self.ctx.limits)
            self.frame.emit(to_qimage(img), stats)
            time.sleep(max(0.0, self.poll - (time.monotonic() - t0)))
