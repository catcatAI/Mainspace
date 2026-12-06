# R1 Input source manifest

**Retrieval date:** 2026-12-07  
**Snapshot policy:** immutable upstream tag/release where available; official standards pages otherwise. Git tag object and peeled commit are both recorded for annotated tags. Hashes are in `SHA256SUMS`.

## 1. Upstream code and release identities

| Component | Version / ref | Exact commit identity | Upstream | Local evidence | License notes |
|---|---|---|---|---|---|
| Linux stable | `v7.3.8` | tag `53df84e4449b39a4d2c77931ef3da4e1743832e8`; peeled `5c986616994475d0e5f56f22dfddd2fadcd2c07b` | [stable Linux tree](https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/) | `linux-v7.3.8/` | Kernel source files carry file-level SPDX; core implementation generally GPL-2.0-only. UAPI headers and docs require their own notices. `COPYING` included. Do not copy code without per-file license review. |
| libevdev | `1.14.0` (official release tarball, 2026-10-07) | archive SHA-256 in `SHA256SUMS` | [freedesktop libevdev releases](https://www.freedesktop.org/software/libevdev/) | `libevdev-1.14.0/`, `libevdev-1.14.0.tar.xz` | MIT; `COPYING` included. Required by libinput at >=1.10.0. |
| libinput | `1.32.0` | `5cf833b572f5a33663888da321dce0ba1abd82a2` | [libinput GitLab](https://gitlab.freedesktop.org/libinput/libinput) | `libinput-1.32.0/` | MIT; `COPYING` included. |
| systemd | `v262` | tag `1f7dffaf714cc4488159c498b7a17cf34c5a96d5`; peeled `8cc40e0c5e9234bf45084751ac53b1fbfe70b492` | [systemd GitHub](https://github.com/systemd/systemd) | `systemd-v262/` | Mixed project. Sample `logind-session-device.c` is LGPL-2.1-or-later; `udev-rules.c` is GPL-2.0-or-later. Use each file's SPDX notice. |
| BlueZ | `5.86` | tag `6bc24b828a0394c43c9d844953ab0ba07e1c63e6`; peeled `74770b1fd2be612f9c2cf807db81fcdcc35e6560` | [BlueZ GitHub](https://github.com/bluez/bluez) | `bluez-5.86/` | Sample sources declare GPL-2.0-or-later; root `COPYING` included. |
| Fcitx5 | `5.1.12` | tag `044238901f880461b45e98cba07187097a0b8218`; peeled `7d71627695b49c06a4270f4d8106e84afb75cddb` | [Fcitx5 GitHub](https://github.com/fcitx/fcitx5) | `fcitx5-5.1.12/` | Sample C++ sources declare LGPL-2.1-or-later. Protocol XML has its own MIT-style notice. No root `COPYING` file at this tag path; use per-file SPDX. |
| libxkbcommon | `xkbcommon-1.13.2` | tag `322bf223710e9d3a646dd345896eb4e7a83f8c41`; peeled `d1442aaa6b635551182e83c3b55037f4c118c962` | [libxkbcommon GitHub](https://github.com/xkbcommon/libxkbcommon) | `libxkbcommon-1.13.2/` | MIT; `LICENSE` included. |
| xkeyboard-config | `xkeyboard-config-2.49` | `2ec770a0085bf776de749e185ca40e50213fb21f` | [xkeyboard-config GitLab](https://gitlab.freedesktop.org/xkeyboard-config/xkeyboard-config) | `xkeyboard-config-2.49.tar.gz`, `xkeyboard-config-2.49/` | Mixed per-file notices/data licensing; `COPYING` included. Do not assign one blanket license to all keymap data. |
| wayland-protocols | `1.49` | `ee78491a237eaff9389a0ccf8680521d074407d3` | [wayland-protocols GitLab](https://gitlab.freedesktop.org/wayland/wayland-protocols) | `wayland-protocols-1.49/unstable/text-input/text-input-unstable-v3.xml` | XML includes its own permissive MIT-style copyright notice; protocol is explicitly unstable. |

## 2. Standards and vendor documents

| Document | Version/date | Official source | Local evidence | Use and restrictions |
|---|---|---|---|---|
| USB Device Class Definition for HID | 1.11 | [USB-IF PDF](https://www.usb.org/sites/default/files/hid1_11.pdf) | `usb-if/Device_Class_Definition_HID_1.11.pdf` and `.txt` | Normative HID class/report-descriptor reference. USB-IF copyright; local research copy only, not code license. |
| HID Usage Tables | 1.7 (2026-01-26) | [USB-IF PDF](https://www.usb.org/sites/default/files/hut1_7.pdf) | `usb-if/HID_Usage_Tables_1.7.pdf` and `.txt` | Usage Page/Usage definitions shared across transports. USB-IF copyright; local research copy only. |
| HID over GATT Profile | 1.2 (2026-04-21) | [Bluetooth SIG HTML](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/hogp_v1-2_1777405843/HOGP_v1.2/out/en/index-en.html) | `bluetooth/HOGP_v1.2.html` | BLE/GATT HID, security, HID ISO/SCI. Bluetooth SIG specification copyright; no code reuse implied. |
| Human Interface Device Profile | 1.1.2ed2 (2026-08-11) | [Bluetooth SIG HTML](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/hid_v1-1-2ed2_1786486255/HID_v1.1.2ed2/out/en/index-en.html) | `bluetooth/HID_v1.1.2ed2.html` | Classic BR/EDR HID over L2CAP; HOGP 1.2 references HID Profile 1.1.2 or later. Copyrighted specification. |
| HID over I2C | Protocol 1.0; official public overview last updated 2025-04-09 | [Microsoft Learn](https://learn.microsoft.com/en-us/windows-hardware/drivers/hid/hid-over-i2c-guide) | URL only; Linux `i2c-hid` source/Kconfig downloaded | Full normative protocol PDF was not retrieved from an authoritative public source. Microsoft overview plus Linux source is not a claim of complete protocol review. |
| HID over SPI Protocol Specification | 1.0 (Microsoft Download Center publication 2024-07-15; document copyright 2021) | [Microsoft PDF](https://download.microsoft.com/download/c/a/0/ca07aef3-3e10-4022-b1e9-c98cea99465d/HidSpiProtocolSpec.pdf) | `microsoft/HID_over_SPI_Protocol_Specification_1.0.pdf` and `.txt` | Separate SPB transport specification; Microsoft Community Promise applies as stated in document. Linux upstream SPI-HID support was not established in this R1 baseline. |

## 3. Relevant official manuals and implementation references

- Linux Input subsystem: <https://docs.kernel.org/input/input.html>
- Linux event codes and `SYN_REPORT` / `SYN_DROPPED`: <https://docs.kernel.org/input/event-codes.html>
- Linux multi-touch protocol: <https://docs.kernel.org/input/multi-touch-protocol.html>
- Linux HID documentation: <https://docs.kernel.org/hid/>
- libevdev documentation and `SYN_DROPPED` synchronization: <https://www.freedesktop.org/software/libevdev/doc/latest/syn_dropped.html>
- libinput 1.32.0 documentation: <https://wayland.freedesktop.org/libinput/doc/1.32.0/>
- libinput architecture and udev/path contexts: <https://wayland.freedesktop.org/libinput/doc/1.32.0/architecture.html>
- libinput gestures: <https://wayland.freedesktop.org/libinput/doc/1.32.0/gestures.html>
- libinput API / `open_restricted()` / event dispatch: <https://wayland.freedesktop.org/libinput/doc/1.32.0/api/>
- systemd 262 `sd-login`: <https://www.freedesktop.org/software/systemd/man/262/sd-login.html>
- systemd login1 D-Bus device API: <https://www.freedesktop.org/software/systemd/man/262/org.freedesktop.login1.html>
- Fcitx5 Wayland integration: <https://fcitx-im.org/wiki/Using_Fcitx_5_on_Wayland>
- Fcitx5 input method engines: <https://fcitx-im.org/wiki/Input_method_engines/en>
- Fcitx5 developer addon model: <https://wjjsn.github.io/fcitx-doc/en/guide/Developers/BasicConcepts.html>
- libxkbcommon documentation: <https://xkbcommon.org/doc/current/>

## 4. Download and verification method

- Source files were fetched from the exact tag/ref listed above; tag commit IDs were queried independently using upstream GitHub/GitLab/kernel.org tag metadata.
- The xkeyboard-config release archive was listed first; only selected `COPYING`, build/rules files, `keycodes/evdev`, `symbols/us`, and `symbols/tw` were extracted.
- USB-IF, Bluetooth SIG and Microsoft specification documents were downloaded from the publishers' official URLs. PDF text extraction is included only to make local static review searchable.
- No configure, Meson, CMake, build, test, install, module load, driver execution, hardware probe or device operation was performed.
- `sha256sum -c SHA256SUMS` is the integrity check for this local evidence snapshot.
