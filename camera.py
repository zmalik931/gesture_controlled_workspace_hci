import re
import subprocess
import threading
import time

import imageio_ffmpeg
import numpy as np

# Video format sent by the camera. MJPEG worked best on this laptop.
# If the picture ever looks wrong, try [] (automatic) or ["-pixel_format", "yuyv422"].
DEFAULT_FORMAT = ["-vcodec", "mjpeg"]


def list_cameras(ffmpeg):
    """Names of the cameras DirectShow can see."""
    result = subprocess.run(
        [ffmpeg, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    names = []
    section = None
    for line in result.stderr.splitlines():
        if "DirectShow video devices" in line:
            section = "video"
            continue
        if "DirectShow audio devices" in line:
            section = "audio"
            continue
        if "Alternative name" in line:
            continue
        m = re.search(r'"([^"]+)"\s*(?:\(([^)]*)\))?', line)
        if not m:
            continue
        name, kind = m.group(1), m.group(2)
        is_video = ("video" in kind) if kind else (section == "video")
        if is_video and name not in names:
            names.append(name)
    return names


class FfmpegCamera:
    """Reads the webcam through ffmpeg in a background thread.

    Use read() to get the newest frame as (frame_bgr, frame_id).
    """

    def __init__(self, width=640, height=480, fps=30, device=0, extra=None):
        self.width = width
        self.height = height
        self.fps = fps
        self.device = device
        self.extra = list(DEFAULT_FORMAT if extra is None else extra)
        self._ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        self._proc = None
        self._thread = None
        self._err_thread = None
        self._lock = threading.Lock()
        self._frame = None
        self._frame_id = 0
        self._stop = False
        self._errors = []

    def _build_cmd(self):
        names = list_cameras(self._ffmpeg)
        if not names:
            raise RuntimeError("ffmpeg found no cameras.")
        name = names[min(self.device, len(names) - 1)]
        print("Using camera:", name)
        return [self._ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "dshow",
                *self.extra, "-video_size", f"{self.width}x{self.height}",
                "-framerate", str(self.fps), "-i", f"video={name}",
                "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]

    def start(self, timeout=8.0):
        cmd = self._build_cmd()
        self._proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self._thread = threading.Thread(target=self._read_frames, daemon=True)
        self._err_thread = threading.Thread(target=self._read_errors, daemon=True)
        self._thread.start()
        self._err_thread.start()

        end = time.time() + timeout
        while time.time() < end:
            if self._frame is not None:
                return
            if self._proc.poll() is not None:
                break
            time.sleep(0.05)
        message = " ".join(self._errors[-5:]) or "no frames received"
        self.stop()
        raise RuntimeError("Camera did not start: " + message)

    def _read_frames(self):
        size = self.width * self.height * 3
        while not self._stop:
            raw = self._proc.stdout.read(size)
            if len(raw) < size:
                break
            frame = np.frombuffer(raw, np.uint8).reshape(self.height, self.width, 3)
            with self._lock:
                self._frame = frame
                self._frame_id += 1

    def _read_errors(self):
        for line in self._proc.stderr:
            self._errors.append(line.decode("utf-8", errors="replace").strip())
            del self._errors[:-20]

    def read(self):
        with self._lock:
            return self._frame, self._frame_id

    def stop(self):
        self._stop = True
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()