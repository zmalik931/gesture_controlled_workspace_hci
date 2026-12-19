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

    def _build_cmd(self, name, video_format, ask_size):
        cmd = [self._ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "dshow", *video_format]
        if ask_size:
            cmd += ["-video_size", f"{self.width}x{self.height}", "-framerate", str(self.fps)]
        # "-vf scale" makes sure every frame has the size we expect, whatever the camera sends
        return cmd + ["-i", f"video={name}", "-vf", f"scale={self.width}:{self.height}",
                      "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]

   
def start(self, timeout=8.0):
    """Automatically detect and try available cameras and formats."""
    names = list_cameras(self._ffmpeg)

    if not names:
        raise RuntimeError(
            "No cameras found. Check camera connection and permissions."
        )

    print("Available cameras:", names)

    # Try the preferred device first, then all remaining cameras.
    preferred = self.device if 0 <= self.device < len(names) else 0
    camera_order = [preferred] + [
        i for i in range(len(names)) if i != preferred
    ]

    attempts = [
        (self.extra, True),  # Preferred format and requested resolution
        ([], True),          # Automatic format and requested resolution
        ([], False),         # Camera's default settings
    ]

    errors = []

    for camera_index in camera_order:
        name = names[camera_index]
        print(f"\nTrying camera {camera_index}: {name}")

        for video_format, ask_size in attempts:
            cmd = self._build_cmd(name, video_format, ask_size)

            message = self._try_start(cmd, timeout)

            if message is None:
                self.device = camera_index
                print("Camera started successfully:", name)
                return

            errors.append(f"{name}: {message}")
            print("Attempt failed:", message)

    raise RuntimeError(
        "Could not start any available camera.\n" + "\n".join(errors[-10:])
    )

    def _try_start(self, cmd, timeout):
        """Return None when frames arrive, otherwise ffmpeg's error text."""
        self._stop = False
        self._frame = None
        self._errors = []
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
                return None
            if self._proc.poll() is not None:
                break
            time.sleep(0.05)
        self.stop()
        self._thread.join(timeout=2)
        self._err_thread.join(timeout=2)
        return " ".join(self._errors[-5:]) or "no frames received"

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