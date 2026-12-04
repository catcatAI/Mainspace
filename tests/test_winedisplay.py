import os, struct, tempfile

from runtime.display import DisplayBroker
from runtime.winedisplay import (parse_xwd, XwdFrame, GuestWindowBridge,
                                discover_guest_windows)


def _make_xwd(w, h, bpp=24, fill=(10, 20, 30)):
    """Build a minimal XWD blob for testing parse_xwd."""
    header_size = 100
    ncolors = 0
    # 25 uint32 header
    hdr = [0]*25
    hdr[0] = header_size
    hdr[1] = 7  # version
    hdr[2] = 2  # ZPixmap
    hdr[3] = 24  # depth
    hdr[4] = w
    hdr[5] = h
    hdr[6] = 0  # xoffset
    hdr[7] = 0  # byte_order (MSBFirst)
    hdr[8] = 32  # bitmap_unit
    hdr[9] = 1  # bitmap_bit_order
    hdr[10] = 32  # bitmap_pad
    hdr[11] = bpp  # bits_per_pixel
    hdr[12] = w * (bpp // 8)  # bytes_per_line
    hdr[13] = 0  # visual_class
    hdr[14] = 0xFF0000  # red_mask
    hdr[15] = 0x00FF00  # green_mask
    hdr[16] = 0x0000FF  # blue_mask
    hdr[17] = 8  # bits_per_rgb
    hdr[18] = 256  # colormap_entries
    hdr[19] = ncolors
    hdr[20] = w  # window_width
    hdr[21] = h  # window_height
    hdr[22] = 0  # window_x
    hdr[23] = 0  # window_y
    hdr[24] = 0  # window_bdrwidth
    data = struct.pack(">25I", *hdr)
    # color map (none)
    # pixel data
    if bpp == 24:
        for _ in range(w * h):
            data += bytes(fill)
    elif bpp == 32:
        for _ in range(w * h):
            data += bytes(fill) + b"\xff"
    return data


def test_parse_xwd_24():
    raw = _make_xwd(4, 3, 24, fill=(1, 2, 3))
    f = parse_xwd(raw)
    assert f.width == 4 and f.height == 3
    assert len(f.rgba) == 4 * 3 * 4
    assert f.rgba[:4] == bytes([1, 2, 3, 255])


def test_parse_xwd_32():
    raw = _make_xwd(2, 2, 32, fill=(5, 6, 7))
    f = parse_xwd(raw)
    assert f.width == 2 and f.height == 2
    assert len(f.rgba) == 2 * 2 * 4


def test_parse_xwd_invalid():
    try:
        parse_xwd(b"\x00" * 50)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_guest_bridge_ensure_surface():
    broker = DisplayBroker()
    bridge = GuestWindowBridge(broker, display=":99", job_id="j1")
    sid = bridge.ensure_surface(4, 4)
    assert sid is not None
    assert bridge.surface_width == 4
    # same size reuses
    sid2 = bridge.ensure_surface(4, 4)
    assert sid2 == sid
    # different size recreates
    sid3 = bridge.ensure_surface(8, 8)
    assert sid3 != sid
    assert bridge.surface_width == 8


def test_guest_bridge_recycle():
    broker = DisplayBroker()
    bridge = GuestWindowBridge(broker, display=":99", job_id="j1")
    bridge.ensure_surface(4, 4)
    assert broker.stats()["alive_surfaces"] == 1
    n = bridge.recycle()
    assert n == 1
    assert broker.stats()["alive_surfaces"] == 0
    assert bridge.surface_id is None


def test_guest_bridge_focus():
    broker = DisplayBroker()
    bridge = GuestWindowBridge(broker, display=":99", job_id="j1")
    sid = bridge.ensure_surface(4, 4)
    assert bridge.focus_window() is True
    assert broker.focus() == sid


def test_guest_bridge_capture_mock():
    """Mock capture_xwd to test capture_and_submit without X11."""
    import runtime.winedisplay as wd
    raw = _make_xwd(2, 2, 24, fill=(1, 2, 3))
    orig = wd.capture_xwd
    wd.capture_xwd = lambda display=None, window_id=None: raw
    try:
        broker = DisplayBroker()
        bridge = GuestWindowBridge(broker, display=":99", job_id="j1")
        res = bridge.capture_and_submit("0xabc")
        assert res["ok"] is True
        assert res["frame_count"] == 1
        assert res["submit"]["generation"] == 1
        assert bridge.stats()["frame_count"] == 1
    finally:
        wd.capture_xwd = orig


def test_guest_bridge_capture_failure():
    import runtime.winedisplay as wd
    def fail(*a, **k):
        raise RuntimeError("no xwd")
    orig = wd.capture_xwd
    wd.capture_xwd = fail
    try:
        broker = DisplayBroker()
        bridge = GuestWindowBridge(broker, display=":99", job_id="j1")
        res = bridge.capture_and_submit("0xabc")
        assert res["ok"] is False
        assert "capture failed" in res["error"]
    finally:
        wd.capture_xwd = orig


def test_discover_guest_windows_no_x11():
    # Should not crash when xwininfo missing
    res = discover_guest_windows(":999", "foo")
    assert isinstance(res, list)