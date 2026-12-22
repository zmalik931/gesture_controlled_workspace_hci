"""Background thread: your FfmpegCamera + MediaPipe HandLandmarker (same calls as hand_test.py).
Emits preview images and GestureFrames to the UI thread. The camera is only opened when started."""
import time
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from core.settings import settings
from tracking.gesture_engine import GestureEngine

MODEL = Path(__file__).resolve().parent.parent / "models" / "hand_landmarker.task"
CONNECTIONS = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
               (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]


class HandWorker(QThread):
    frame_ready = Signal(QImage)
    gestures = Signal(object)
    status = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = True
        self.engine = GestureEngine(settings)

    def stop(self):
        self._running = False

    def run(self):
        try:
            import cv2
            import mediapipe as mp
            from mediapipe.tasks.python import BaseOptions, vision
            from camera import FfmpegCamera
        except Exception as exc:  # missing package or camera.py
            self.status.emit(f"Hand tracking unavailable: {exc}")
            return
        if not MODEL.exists():
            self.status.emit(f"Model file not found: {MODEL}")
            return

        landmarker = cam = None
        try:
            options = vision.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(MODEL)),
                running_mode=vision.RunningMode.VIDEO, num_hands=2)
            landmarker = vision.HandLandmarker.create_from_options(options)
            cam = FfmpegCamera()
            cam.start()
            self.status.emit("Camera starting...")
            start, last_ts, last_id, last_emit, announced = time.time(), -1, -1, 0.0, False
            while self._running:
                frame, frame_id = cam.read()
                if frame is None or frame_id == last_id:
                    time.sleep(0.002)
                    continue
                last_id = frame_id
                frame = cv2.flip(frame, 1)                       # mirror, like hand_test.py
                brightness = float(frame[::8, ::8].mean())
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                ts = int((time.time() - start) * 1000)
                ts = max(ts, last_ts + 1)
                last_ts = ts
                result = landmarker.detect_for_video(
                    mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts)
                hands = [[(p.x, p.y) for p in hand] for hand in result.hand_landmarks]
                gf = self.engine.update(hands, aspect=frame.shape[1] / frame.shape[0])
                gf.brightness = brightness
                self.gestures.emit(gf)
                if not announced:
                    announced = True
                    self.status.emit("Hand tracking active")

                now = time.time()
                if now - last_emit > 1 / 30:
                    last_emit = now
                    h, w = frame.shape[:2]
                    for hand in hands:
                        pts = [(int(x * w), int(y * h)) for x, y in hand]
                        for a, b in CONNECTIONS:
                            cv2.line(frame, pts[a], pts[b], (238, 211, 34), 2)
                        for p in pts:
                            cv2.circle(frame, p, 4, (255, 255, 255), -1)
                    cv2.putText(frame, f"{gf.mode}  hands:{gf.hands}", (10, 26),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                    if brightness < 40:
                        cv2.putText(frame, "Too dark - add light", (10, 54),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)
                    small = cv2.cvtColor(cv2.resize(frame, (320, int(320 * h / w))), cv2.COLOR_BGR2RGB)
                    sh, sw = small.shape[:2]
                    self.frame_ready.emit(QImage(small.data, sw, sh, 3 * sw, QImage.Format_RGB888).copy())
        except Exception as exc:
            self.status.emit(f"Hand tracking stopped: {exc}")
        finally:
            if cam is not None:
                try:
                    cam.stop()
                except Exception:
                    pass
            if landmarker is not None:
                landmarker.close()
