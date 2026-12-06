# R1 Input upstream evidence bundle

**Retrieved:** 2026-12-07  
**Purpose:** static source/document research for Mainspace W6.1-R1 Input and the W4.13-A3 adapter scope gate.  
**Execution:** download, metadata lookup, static text/PDF/HTML/source reading only. No build, configure, install, module load, driver execution, ioctl, device-node, sysfs, firmware write, or hardware probe was performed.

## Contents

- `linux-v7.3.8/`: selected Linux stable source, Kconfig, Input/HID/evdev/HIDP/UHID/uinput/gamepad documentation and implementation.
- `libinput-1.32.0/`: selected libinput source, Meson declarations, udev/path seat backends and MIT license text.
- `libevdev-1.14.0/`: selected evdev synchronization/clock source and MIT license text; upstream release tarball retained.
- `systemd-v262/`: selected logind seat/session/device code, udev rules and `sd-login` manual source.
- `usb-if/`: USB HID 1.11 and HID Usage Tables 1.7 official PDFs plus local text extractions for static review.
- `bluetooth/`: Bluetooth SIG HOGP 1.2 and HID Profile 1.1.2ed2 official HTML documents.
- `bluez-5.86/`: selected BlueZ HOGP-to-UHID implementation and configure declarations.
- `microsoft/`: HID over SPI Protocol Specification 1.0 official PDF and local text extraction.
- `fcitx5-5.1.12/`: selected Fcitx5 frontend/build source and its bundled experimental Wayland input-method/virtual-keyboard XML.
- `libxkbcommon-1.13.2/`: selected keyboard keymap/state/compose implementation and build/license declarations.
- `xkeyboard-config-2.49/`: source archive plus selected keycodes/rules and US/Taiwan symbol data.
- `wayland-protocols-1.49/`: official unstable text-input-v3 XML.
- `SHA256SUMS`: SHA-256 for every file in this evidence bundle except `SHA256SUMS` itself.
- `SOURCE_MANIFEST.md`: source versions, tag/commit identities, upstream URLs, local paths and license cautions.

Only selected source files and data files were downloaded or extracted. Archive paths were listed and individual named files extracted; no build or install script was executed. The bundle is a research snapshot, not a redistributable upstream mirror. Respect each source's license and the standards publishers' copyright terms.

From this directory, verify with `sha256sum -c SHA256SUMS`.
