# W6.1-R1 Input — Upstream Source Research Acceptance

**Decision:** ACCEPTED — generic Linux input-stack evidence baseline only  
**Date:** 2026-12-07  
**Primary report:** `docs/INPUT_HARDWARE_RESEARCH_R1.md`  
**Source bundle:** `research/input_hardware/R1_2026-12-07/`  
**Source manifest:** `research/input_hardware/R1_2026-12-07/SOURCE_MANIFEST.md`

## Research delivered

- Versioned Linux stable v7.3.8 Input/HID/evdev/HIDP/UHID/uinput/gamepad source, Kconfig, static USB device tables and docs; representative xpad firmware-version branches reviewed.
- libinput 1.32.0, libevdev 1.14.0 and systemd v262 source/dependency/lifecycle review.
- USB HID 1.11 and HID Usage Tables 1.7 official documents.
- Bluetooth HID Profile 1.1.2ed2 and HOGP 1.2 official specifications; BlueZ 5.86 HOGP-to-UHID implementation.
- HID-over-I2C official overview and Linux driver evidence; HID-over-SPI 1.0 official Microsoft specification.
- libxkbcommon 1.13.2, xkeyboard-config 2.49, Fcitx5 5.1.12 and wayland-protocols 1.49 source/protocol review.
- Required/optional build dependencies, source versions/commits, license notices, local source paths and SHA-256 manifest.

## Verified design findings

- evdev frame/loss semantics (`SYN_REPORT`, `SYN_DROPPED`), monotonic clock selection and libevdev state reconciliation are documented for A3.
- libinput's event-loop, FD callback, udev/path backend, clock setup, touchpad/touchscreen distinction and no-gamepad boundary are documented.
- logind seat/session FD pause/revoke/resume is separated from InputRouter routing and focus policy.
- USB/I2C/Bluetooth HID transports and `evdev`/`hidraw`/`UHID`/`uinput` responsibilities are distinguished.
- Keyboard layout (xkbcommon + xkeyboard-config) is separated from IME/TextInput (Fcitx/IBus/Wayland); key-repeat authority is an explicit A3 decision.
- Gamepad, Tablet/Pen, Switch/Power, upstream resync-state semantics and vendor HID feature reports are recorded as explicit contract/owner gaps rather than silently coerced into input/1.

## Integrity and execution boundary

- Evidence bundle contains **94 files** at acceptance time; `cd research/input_hardware/R1_2026-12-07 && sha256sum -c SHA256SUMS` passed for all files.
- `git diff --check` passed after documentation/plan updates.
- Only upstream metadata lookup, official source/document download, archive listing, extraction of named data/source files, PDF text extraction and static reading were performed.
- No build/configure/test/install, module load, driver execution, ioctl, device-node/sysfs access, firmware write or hardware probe was performed.

## Explicit exclusions

This ACCEPTED result is **not** a hardware compatibility certification. No target hardware inventory or VID/PID/ACPI/DT-specific driver/firmware matrix was obtained. Full normative HID-over-I2C specification was not retrieved from an authoritative public source. PS/2 legacy, SPI upstream support, vendor-specific quirks/firmware and real-device behavior remain for the later W8 hardware phase. The current input/1 contract still lacks Gamepad/Controller, Tablet/Pen and Switch event types, and has no explicit upstream state-resync marker/reason; A3 must decide whether separate shared-contract gates are needed.

## Decision and next step

W6.1-R1 Input is ACCEPTED as the generic upstream source/document/dependency baseline required before adapter design. W4.13-A3.0 — typed owner-adapter static scope review — becomes the unique next slice. A3.0 is documentation/scope only; no adapters or hardware drivers are authorized by this acceptance.
