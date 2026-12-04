"""Phase 3 顯示整合：Wine/X11 客體視窗 → DisplayBroker 幀橋接（軟體層）。

把客體視窗（Wine/X11）的幀抓取、surface 建立/回收、幀提交、焦點路由
串接成一條可 smoke 驗證的路徑。無 DRM/GPU 依賴。
"""

from __future__ import annotations

import os
import re
import struct
import subprocess
import time
from typing import Any, Optional

from runtime.display import DisplayBroker, Surface


class XwdFrame:
    """解析後的 XWD 幀。"""

    def __init__(self, width: int, height: int, rgba: bytes) -> None:
        self.width = width
        self.height = height
        self.rgba = rgba

    @property
    def size(self) -> int:
        return self.width * self.height * 4

    def to_dict(self) -> dict[str, Any]:
        return {"width": self.width, "height": self.height, "bytes": len(self.rgba)}


def parse_xwd(data: bytes) -> XwdFrame:
    """解析 XWD 二進位為 RGBA 幀。"""
    if len(data) < 100:
        raise ValueError("xwd data too short")
    hdr = struct.unpack(">25I", data[:100])
    header_size = hdr[0]
    width = hdr[4]
    height = hdr[5]
    bits_per_pixel = hdr[11]
    ncolors = hdr[19]
    if width <= 0 or height <= 0:
        raise ValueError("invalid xwd dimensions")
    off = header_size + ncolors * 12
    pix = data[off:]
    # Convert to RGBA
    if bits_per_pixel == 32:
        n = min(len(pix) // 4, width * height)
        rgba = bytearray(n * 4)
        for i in range(n):
            # XWD pixel: 0xRRGGBBAA or 0xAARRGGBB depending on byte order (big-endian header)
            # We treat raw 4 bytes as R,G,B,A (best effort)
            b = pix[i * 4:(i + 1) * 4]
            rgba[i * 4] = b[1] if len(b) > 1 else 0      # R (heuristic)
            rgba[i * 4 + 1] = b[2] if len(b) > 2 else 0   # G
            rgba[i * 4 + 2] = b[3] if len(b) > 3 else 0   # B
            rgba[i * 4 + 3] = 255
        return XwdFrame(width, height, bytes(rgba[:width * height * 4]))
    elif bits_per_pixel == 24:
        n = min(len(pix) // 3, width * height)
        rgba = bytearray(n * 4)
        for i in range(n):
            b = pix[i * 3:(i + 1) * 3]
            # XWD 24bpp is usually BGR or RGB; assume RGB
            rgba[i * 4] = b[0]
            rgba[i * 4 + 1] = b[1]
            rgba[i * 4 + 2] = b[2]
            rgba[i * 4 + 3] = 255
        return XwdFrame(width, height, bytes(rgba[:width * height * 4]))
    else:
        raise ValueError(f"unsupported bits_per_pixel: {bits_per_pixel}")


def capture_xwd(display: str = ":99", window_id: str | None = None) -> bytes:
    """用 xwd 抓取 X11 視窗幀，回傳原始 bytes。"""
    cmd = ["xwd", "-display", display]
    if window_id:
        cmd += ["-id", window_id]
    else:
        cmd += ["-root"]
    proc = subprocess.run(cmd, capture_output=True, timeout=10)
    if proc.returncode != 0:
        raise RuntimeError(f"xwd failed: {proc.stderr.decode(errors='replace')[:200]}")
    return proc.stdout


def discover_guest_windows(display: str = ":99", title_filter: str = "") -> list[dict[str, Any]]:
    """用 xwininfo -tree 探索客體視窗。"""
    try:
        proc = subprocess.run(
            ["xwininfo", "-display", display, "-root", "-tree"],
            capture_output=True, text=True, timeout=10,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    out = []
    for line in proc.stdout.splitlines():
        m = re.search(r"(0x[0-9a-fA-F]+)\s+\"([^\"]*)\"", line)
        if m:
            wid, title = m.group(1), m.group(2)
            if title_filter and title_filter.lower() not in title.lower():
                continue
            # parse geometry (appears after the window class in parens)
            gm = re.search(r"\)\s+(\d+)x(\d+)", line)
            w, h = (int(gm.group(1)), int(gm.group(2))) if gm else (0, 0)
            out.append({"window_id": wid, "title": title, "width": w, "height": h})
    return out


class GuestWindowBridge:
    """客體視窗 → DisplayBroker 幀橋接。"""

    def __init__(self, broker: DisplayBroker, display: str = ":99",
                 job_id: str = "guest") -> None:
        self.broker = broker
        self.display = display
        self.job_id = job_id
        self.surface_id: str | None = None
        self.surface_width: int = 0
        self.surface_height: int = 0
        self._last_generation: int = 0
        self._frame_count: int = 0
        self._errors: list[str] = []

    def discover(self, title_filter: str = "") -> list[dict[str, Any]]:
        return discover_guest_windows(self.display, title_filter)

    def ensure_surface(self, width: int, height: int) -> str:
        """建立或重用 surface（尺寸變更時重建）。"""
        if (self.surface_id is not None and
                (width != self.surface_width or height != self.surface_height)):
            # recycle old surface
            self.broker.destroy_surface(self.surface_id)
            self.surface_id = None
        if self.surface_id is None:
            s = self.broker.create_surface(self.job_id, width, height)
            self.surface_id = s.surface_id
            self.surface_width = width
            self.surface_height = height
        return self.surface_id

    def capture_and_submit(self, window_id: str | None = None) -> dict[str, Any]:
        """抓取一幀並提交到 DisplayBroker。"""
        try:
            raw = capture_xwd(self.display, window_id)
        except Exception as e:  # noqa: BLE001
            self._errors.append(str(e))
            return {"ok": False, "error": f"capture failed: {e}"}
        try:
            frame = parse_xwd(raw)
        except Exception as e:  # noqa: BLE001
            self._errors.append(str(e))
            return {"ok": False, "error": f"parse failed: {e}"}
        sid = self.ensure_surface(frame.width, frame.height)
        r = self.broker.submit_frame(sid, frame.rgba)
        if r.get("ok"):
            self._frame_count += 1
            self._last_generation = r["generation"]
        else:
            self._errors.append(r.get("error", "submit failed"))
        return {
            "ok": r.get("ok", False),
            "surface_id": sid,
            "frame": frame.to_dict(),
            "submit": r,
            "frame_count": self._frame_count,
        }

    def recycle(self) -> int:
        """回收此 job 的所有 surface。"""
        n = self.broker.recycle_job(self.job_id)
        self.surface_id = None
        self.surface_width = 0
        self.surface_height = 0
        self._last_generation = 0
        return n

    def focus_window(self, surface_id: str | None = None) -> bool:
        sid = surface_id or self.surface_id
        return self.broker.set_focus(sid)

    def stats(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "display": self.display,
            "surface_id": self.surface_id,
            "surface_size": [self.surface_width, self.surface_height],
            "frame_count": self._frame_count,
            "last_generation": self._last_generation,
            "errors": self._errors[-5:],
            "broker_stats": self.broker.stats(),
        }


def smoke_bridge(display: str = ":99", title_filter: str = "FIRMWARE") -> dict[str, Any]:
    """端到端 smoke：探索 → 抓幀 → 提交 → 合成 → 回收。"""
    broker = DisplayBroker()
    bridge = GuestWindowBridge(broker, display=display, job_id="smoke")
    windows = bridge.discover(title_filter)
    if not windows:
        return {"ok": False, "reason": "no guest windows found", "windows": []}
    # pick largest window
    target = max(windows, key=lambda w: w["width"] * w["height"])
    res = bridge.capture_and_submit(target["window_id"])
    if not res.get("ok"):
        return {"ok": False, "reason": res.get("error"), "windows": windows, "capture": res}
    comp = broker.composite()
    bridge.focus_window()
    recycled = bridge.recycle()
    return {
        "ok": True,
        "windows": windows,
        "target": target,
        "capture": res,
        "composite": comp,
        "recycled": recycled,
        "stats": bridge.stats(),
    }


__all__ = ["XwdFrame", "parse_xwd", "capture_xwd", "discover_guest_windows",
           "GuestWindowBridge", "smoke_bridge"]