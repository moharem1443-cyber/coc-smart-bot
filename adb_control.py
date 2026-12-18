"""التحكم بالمحاكي/الجوال عبر ADB (لقطة شاشة + نقر + سحب)."""
import io
import random
import shutil
import subprocess
import time

from PIL import Image


class ADBError(Exception):
    pass


def find_adb(custom=""):
    if custom:
        return custom
    return shutil.which("adb") or "adb"


def list_devices(adb_path="adb"):
    try:
        out = subprocess.run([adb_path, "devices"], capture_output=True,
                             text=True, timeout=15).stdout
    except Exception as e:  # noqa
        raise ADBError(f"تعذر تشغيل adb: {e}")
    devs = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devs.append(parts[0])
    return devs


class Device:
    def __init__(self, serial="", adb_path="adb"):
        self.adb = adb_path
        self.serial = serial
        self.size = (0, 0)

    def _base(self):
        cmd = [self.adb]
        if self.serial:
            cmd += ["-s", self.serial]
        return cmd

    def _run(self, *args, timeout=20, text=False):
        try:
            r = subprocess.run(self._base() + list(args), capture_output=True,
                               timeout=timeout, text=text)
        except subprocess.TimeoutExpired:
            raise ADBError("انتهت مهلة أمر adb")
        if r.returncode != 0:
            err = r.stderr if text else r.stderr.decode("utf-8", "ignore")
            raise ADBError(f"adb error: {err.strip()}")
        return r.stdout

    def screenshot(self):
        """يرجع (PNG bytes, (w,h))."""
        data = self._run("exec-out", "screencap", "-p", timeout=30)
        if not data.startswith(b"\x89PNG"):
            data = data.replace(b"\r\n", b"\n")
        img = Image.open(io.BytesIO(data))
        self.size = img.size
        return data, img.size

    # --- الإدخال ---
    def tap(self, x, y, jitter=6):
        x += random.randint(-jitter, jitter)
        y += random.randint(-jitter, jitter)
        self._run("shell", "input", "tap", str(int(x)), str(int(y)))

    def hold(self, x, y, ms=600):
        self._run("shell", "input", "swipe", str(int(x)), str(int(y)),
                  str(int(x)), str(int(y)), str(int(ms)))

    def swipe(self, x1, y1, x2, y2, ms=300):
        self._run("shell", "input", "swipe", str(int(x1)), str(int(y1)),
                  str(int(x2)), str(int(y2)), str(int(ms)))

    def to_px(self, nx, ny):
        """تحويل إحداثيات 0-1000 إلى بكسل حقيقي."""
        w, h = self.size
        return nx / 1000.0 * w, ny / 1000.0 * h


def human_sleep(a, b=None):
    time.sleep(random.uniform(a, b if b else a * 1.4))
