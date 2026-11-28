import time
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

from camera import FfmpegCamera

HERE = Path(__file__).parent
MODEL = str(HERE / "models" / "hand_landmarker.task")

# Which landmark points connect to which (the hand skeleton)
CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
]


def main():
    options = vision.HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=MODEL),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=2,
    )
    landmarker = vision.HandLandmarker.create_from_options(options)

    cam = FfmpegCamera()
    cam.start()

    start = time.time()
    last_ts = -1
    last_id = -1
    last_frame_time = start
    fps = 0.0

    try:
        while True:
            frame, frame_id = cam.read()
            if frame is None or frame_id == last_id:
                if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                    break
                time.sleep(0.002)
                continue
            last_id = frame_id

            frame = cv2.flip(frame, 1)  # mirror, so movement feels natural
            brightness = float(frame[::8, ::8].mean())
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

            # MediaPipe needs timestamps that always increase
            ts = int((time.time() - start) * 1000)
            if ts <= last_ts:
                ts = last_ts + 1
            last_ts = ts

            result = landmarker.detect_for_video(image, ts)

            h, w = frame.shape[:2]
            for hand in result.hand_landmarks:
                pts = [(int(p.x * w), int(p.y * h)) for p in hand]
                for a, b in CONNECTIONS:
                    cv2.line(frame, pts[a], pts[b], (238, 211, 34), 2)
                for p in pts:
                    cv2.circle(frame, p, 4, (255, 255, 255), -1)

            now = time.time()
            fps = 0.9 * fps + 0.1 * (1.0 / max(now - last_frame_time, 1e-3))
            last_frame_time = now
            cv2.putText(frame, f"FPS: {fps:.0f}  Hands: {len(result.hand_landmarks)}",
                        (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            if brightness < 40:
                cv2.putText(frame, f"Too dark ({brightness:.0f}) - add light in front of you",
                            (10, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2)

            cv2.imshow("Hand test - press Q to quit", frame)
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break
    finally:
        cam.stop()
        cv2.destroyAllWindows()
        landmarker.close()


if __name__ == "__main__":
    main()