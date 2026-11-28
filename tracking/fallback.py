"""Camera-failure helpers: recognise failure messages from the hand worker and detect a camera that never delivers
an image. The pages then stop tracking, explain what happened in plain words and keep the mouse fully usable."""
from PySide6.QtCore import QObject, QTimer, Signal

FAIL_PREFIXES = ("Hand tracking unavailable", "Model file not found", "Hand tracking stopped")
NO_IMAGE_TEXT = "No camera image arrived - another app may be using the camera, or it is unplugged"


def is_failure(text: str) -> bool:
    return text.startswith(FAIL_PREFIXES)


def friendly(text: str) -> str:
    """Plain-language version of a technical failure message."""
    if text.startswith("Model file not found"):
        return ("Hand tracking can't start because the hand model file is missing. Copy hand_landmarker.task into the "
                "models folder. The mouse and keyboard still work for everything.")
    return (f"Hand tracking isn't available right now ({text.split(':', 1)[-1].strip() or text}). "
            "The mouse and keyboard still work for everything.")


class FrameWatchdog(QObject):
    """Fires timed_out if no camera frame arrives within `seconds` after start()."""
    timed_out = Signal()

    def __init__(self, seconds=10, parent=None):
        super().__init__(parent)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(int(seconds * 1000))
        self._timer.timeout.connect(self.timed_out)

    def start(self):
        self._timer.start()

    def frame_seen(self):
        if self._timer.isActive():
            self._timer.stop()

    def stop(self):
        self._timer.stop()
