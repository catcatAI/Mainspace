#!/usr/bin/env python3
"""Manual browser E2E for the local Mainspace Demo (D6.5.3).

Not collected by pytest (filename does not match test_*.py). Requires the
Python Playwright package and its Chromium browser:

    PYTHONPATH=/path/to/playwright-packages python3 tests/demo_browser_e2e.py

The script starts the real Demo server subprocess on 127.0.0.1 with a fresh
temporary state root, drives the actual UI in headless Chromium, restarts
the server on the same root, and exercises the seeded-legacy-workspace
settings flow on a second root. It prints only step markers (never
passwords, cookies or recovery codes).
"""

from __future__ import annotations

import argparse
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MARKER = "Mainspace Demo A persistence check"
PASSWORD = "e2e-password-strong"
NEW_PASSWORD = "e2e-recovered-password-strong"


def log(step: str) -> None:
    print(f"E2E_STEP_OK {step}", flush=True)


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def start_server(root: Path, port: int) -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, str(REPO_ROOT / "ui" / "server.py"),
         "--root", str(root), "--port", str(port)],
        cwd=REPO_ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    deadline = time.time() + 60
    while time.time() < deadline:
        if proc.poll() is not None:
            output = proc.stdout.read() if proc.stdout else ""
            raise SystemExit(f"demo server exited early rc={proc.returncode}\n{output}")
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/bootstrap", timeout=2
            ) as response:
                if response.status == 200:
                    return proc
        except OSError:
            pass
        time.sleep(0.25)
    proc.kill()
    raise SystemExit("demo server did not become ready")


def stop_server(proc: subprocess.Popen, *, expect_exit_zero: bool = True) -> int:
    if proc.poll() is None:
        # SIGINT takes the server's KeyboardInterrupt -> coordinator path and
        # releases the legacy runtime lock; SIGTERM would leave it held and
        # make the same root unrestartable (known fail-closed limitation).
        proc.send_signal(signal.SIGINT)
        try:
            rc = proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.terminate()
            rc = proc.wait(timeout=10)
    else:
        rc = proc.returncode
    if expect_exit_zero:
        assert rc == 0, f"server exit code {rc}, expected clean 0"
    return rc


class Dialogs:
    def __init__(self):
        self.answers: list[str] = []

    def handle(self, dialog) -> None:
        value = self.answers.pop(0) if self.answers else None
        dialog.accept(value) if value is not None else dialog.accept()


def wait_text(page, selector, needle, timeout=15):
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        try:
            last = page.inner_text(selector)
        except Exception:
            last = ""
        if needle in last:
            return last
        page.wait_for_timeout(200)
    raise AssertionError(f"{selector} did not contain {needle!r}; last text={last!r}")


def wait_value(page, selector, expected, timeout=15):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = page.input_value(selector)
        if last == expected:
            return last
        page.wait_for_timeout(200)
    raise AssertionError(f"{selector} value {last!r} != expected {expected!r}")


def wait_enabled(page, selector, timeout=15):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if page.is_enabled(selector):
            return
        page.wait_for_timeout(200)
    raise AssertionError(f"{selector} remained disabled")


def register_and_login(page, name="E2E User"):
    page.wait_for_selector("#register-form", state="visible", timeout=15000)
    page.fill("#register-name", name)
    page.fill("#register-password", PASSWORD)
    page.click("#register-form button[type=submit]")
    page.wait_for_selector("#login-form", state="visible", timeout=15000)
    page.fill("#login-password", PASSWORD)
    page.click("#login-form button[type=submit]")
    page.wait_for_selector("#app-shell", state="visible", timeout=15000)


def login(page, password):
    page.wait_for_selector("#login-form", state="visible", timeout=15000)
    page.fill("#login-password", password)
    page.click("#login-form button[type=submit]")
    page.wait_for_selector("#app-shell", state="visible", timeout=15000)


CAPSULE_RAIL_TOGGLES = {
    "workspace-panel": "#workspace-toggle",
    "checkpoint-panel": "#checkpoint-toggle",
}


def open_tray(page):
    # Host status and the Demo shutdown control live in the SystemTray surface.
    page.click("#tray-open")
    page.wait_for_selector("#system-tray", state="visible", timeout=15000)


def focus_capsule(page, panel_id):
    # OS surfaces start collapsed; recall them through their rail control.
    visible = page.evaluate(
        "(panelId) => { const c = document.querySelector(`.capsule[data-panel=\"${panelId}\"]`); "
        "return !!(c && !c.hidden); }",
        panel_id,
    )
    if not visible:
        toggle = CAPSULE_RAIL_TOGGLES.get(panel_id)
        if toggle:
            page.click(toggle)
        page.wait_for_selector(f'.capsule[data-panel="{panel_id}"]', state="visible", timeout=15000)
    page.evaluate(
        "(panelId) => { const c = document.querySelector(`.capsule[data-panel=\"${panelId}\"]`); "
        "if (c) c.dispatchEvent(new PointerEvent('pointerdown', {bubbles: true})); }",
        panel_id,
    )


def launch_app(page, app_id_suffix, panel_selector):
    # Launchers show a localized display name, so select by the stable app id.
    page.locator(f'#apps button[data-app-id$="{app_id_suffix}"]').first.click()
    page.wait_for_selector(panel_selector, state="visible", timeout=15000)


def scenario_clean_root(browser, base_root: Path) -> None:
    root = base_root / "clean-state"
    port = free_port()
    proc = start_server(root, port)
    base = f"http://127.0.0.1:{port}"
    dialogs = Dialogs()
    try:
        context = browser.new_context()
        page = context.new_page()
        page.on("dialog", dialogs.handle)
        page.goto(base + "/", wait_until="networkidle")
        assert page.is_visible("#register-form")
        assert page.is_hidden("#app-shell")
        log("first_run_registration_visible")

        # Private diagnostics must fail closed before authentication.
        denied = page.evaluate(
            "async () => { const r = await fetch('/api/doctor', {cache: 'no-store'}); "
            "const body = await r.text(); return [r.status, body]; }"
        )
        assert denied[0] == 401, f"private diagnostics status {denied[0]}"
        assert "password" not in denied[1].lower() and "secret" not in denied[1].lower(), denied[1]
        log("private_diagnostics_denied_before_login")

        register_and_login(page)
        assert "E2E User" in page.inner_text("#account-label")
        cookies = context.cookies()
        session_cookies = [c for c in cookies if c["name"] == "mainspace_session"]
        assert session_cookies and session_cookies[0]["httpOnly"] is True
        storage = page.evaluate(
            "() => ({local: Object.keys(localStorage), session: sessionStorage.length})"
        )
        # Only non-sensitive preferences/layout may persist locally.
        assert set(storage["local"]) <= {"mainspace-lang", "mainspace-canvas-layout-v1", "mainspace-ui-profile"}, storage
        assert storage["session"] == 0, storage
        log("register_login_httponly_cookie_no_browser_storage")

        # Language toggle: English chrome, then back to zh-Hant.
        page.select_option("#lang-select", "en")
        wait_text(page, "#settings-open", "System Settings")
        assert page.evaluate("document.documentElement.lang") == "en"
        # App panels and their status messages follow the language, not only the chrome.
        launch_app(page, "engineering-calculator", "#calculator-panel")
        page.fill("#calculator-args", "10,9.81")
        page.click("#calculator-run")
        wait_text(page, "#calculator-result", "Result: 98.1")
        page.select_option("#lang-select", "zh-Hant")
        wait_text(page, "#logout", "登出／鎖定")
        page.click("#calculator-run")
        wait_text(page, "#calculator-result", "結果：98.1")
        log("language_toggle_en_zh")

        # Reload returns to the login form (current session contract); the
        # server-side session is superseded by a fresh login.
        page.reload(wait_until="networkidle")
        page.wait_for_selector("#login-form", state="visible", timeout=15000)
        assert page.is_hidden("#app-shell")
        login(page, PASSWORD)
        log("reload_requires_login_again")

        # Calculator: F = m * a with m=10, a=9.81 -> 98.1
        launch_app(page, "engineering-calculator", "#calculator-panel")
        page.fill("#calculator-args", "10,9.81")
        page.click("#calculator-run")
        wait_text(page, "#calculator-result", "98.1")
        log("calculator_force_98_1")

        # Spatial capsule: visible on canvas, draggable, minimizable, refocusable.
        page.wait_for_selector('.capsule[data-panel="calculator-panel"]', state="visible", timeout=15000)
        capsule = page.locator('.capsule[data-panel="calculator-panel"]')
        header = page.locator('.capsule[data-panel="calculator-panel"] .capsule-header')
        before = capsule.bounding_box()
        header_box = header.bounding_box()
        page.mouse.move(header_box["x"] + 40, header_box["y"] + 10)
        page.mouse.down()
        page.mouse.move(header_box["x"] + 110, header_box["y"] + 60, steps=8)
        page.mouse.up()
        after = capsule.bounding_box()
        assert after["x"] > before["x"] + 30 and after["y"] > before["y"] + 20, (before, after)
        header.locator("button").first.click()
        page.wait_for_selector('.capsule[data-panel="calculator-panel"]', state="hidden", timeout=15000)
        page.locator('#apps button[data-app-id$="engineering-calculator"]').first.click()
        page.wait_for_selector('.capsule[data-panel="calculator-panel"]', state="visible", timeout=15000)
        log("capsule_drag_minimize_refocus")

        page.click("#start-open")
        page.wait_for_selector("#start-folder", state="visible", timeout=15000)
        page.click("#start-close")
        page.wait_for_selector("#start-folder", state="hidden", timeout=15000)
        log("start_folder_open_close")

        # Axis node refocuses a minimized capsule; wheel over the canvas
        # scrolls the nearer axis (capsule layer translates).
        page.locator('.capsule[data-panel="calculator-panel"] .capsule-header button').first.click()
        page.wait_for_selector('.capsule[data-panel="calculator-panel"]', state="hidden", timeout=15000)
        page.locator('.axis-node[data-app="org.mainspace.engineering-calculator"]').click()
        page.wait_for_selector('.capsule[data-panel="calculator-panel"]', state="visible", timeout=15000)
        before_box = page.locator('.capsule[data-panel="calculator-panel"]').bounding_box()
        canvas_box = page.locator("#workspace-canvas").bounding_box()
        # Neutral center: wheel must not move any axis (transform unchanged).
        transform_before = page.evaluate("document.getElementById('capsule-layer').style.transform")
        page.mouse.move(canvas_box["x"] + canvas_box["width"] * 0.5, canvas_box["y"] + canvas_box["height"] * 0.5)
        page.mouse.wheel(0, 240)
        page.wait_for_timeout(300)
        assert page.evaluate("document.getElementById('capsule-layer').style.transform") == transform_before
        # Find a point that is on an axis branch (outside the neutral center,
        # outside the capsule itself) using the page's own hit-distance helper.
        point = page.evaluate(
            "() => { const c = document.getElementById('workspace-canvas'); const r = c.getBoundingClientRect();"
            " const cap = document.querySelector('.capsule[data-panel=calculator-panel]').getBoundingClientRect();"
            " for (let x = r.width * 0.12; x < r.width * 0.95; x += 31) {"
            " for (let y = r.height * 0.12; y < r.height * 0.92; y += 31) {"
            " if (Math.hypot(x - r.width / 2, y - r.height / 2) <= 90) continue;"
            " if (x + r.left > cap.left - 4 && x + r.left < cap.right + 4 && y + r.top > cap.top - 4 && y + r.top < cap.bottom + 4) continue;"
            " if (Math.min(axisDistance(x, y, 'x'), axisDistance(x, y, 'y')) <= 20) return {x: r.left + x, y: r.top + y};"
            " } } return null; }"
        )
        assert point, "no axis branch point found"
        page.mouse.move(point["x"], point["y"])
        page.mouse.wheel(0, 240)
        page.wait_for_timeout(400)
        after_box = page.locator('.capsule[data-panel="calculator-panel"]').bounding_box()
        assert after_box["x"] != before_box["x"] or after_box["y"] != before_box["y"], (before_box, after_box)
        assert page.evaluate("document.getElementById('capsule-layer').style.transform") != transform_before
        log("axis_node_and_wheel_scroll")

        # Text editor: create + save the acceptance marker document.
        launch_app(page, "text-editor", "#text-editor-panel")
        page.fill("#text-editor-path", "demo-a-acceptance-note.txt")
        page.click("#text-editor-new")
        # document.new clears the editor asynchronously; wait for it before typing.
        wait_text(page, "#text-editor-result", "已建立空白文件")
        page.fill("#text-editor-content", MARKER)
        page.click("#text-editor-save")
        # Explicit save reports on #message; autosave reports on the editor status.
        deadline = time.time() + 15
        while time.time() < deadline:
            if "已保存" in page.inner_text("#message") or "已自動保存" in page.inner_text("#text-editor-result"):
                break
            page.wait_for_timeout(200)
        else:
            raise AssertionError("text editor save was not reported")
        log("text_editor_create_save")

        # File manager: list sees the file; rename via prompt dialogs.
        launch_app(page, "file-manager", "#file-manager-panel")
        page.fill("#file-manager-path", "")
        page.click("#file-manager-list")
        wait_text(page, "#file-manager-result", "demo-a-acceptance-note.txt")
        dialogs.answers = ["demo-a-acceptance-note.txt", "demo-a-acceptance-renamed.txt"]
        page.click("#file-manager-rename")
        wait_text(page, "#file-manager-result", "demo-a-acceptance-renamed.txt")
        listed = page.inner_text("#file-manager-result")
        assert "demo-a-acceptance-note.txt" not in listed
        log("file_manager_rename")

        # Cross-app fault matrix: stopping one app must not disturb the others.
        launch_app(page, "engineering-calculator", "#calculator-panel")
        page.click("#calculator-stop")
        page.wait_for_selector("#calculator-panel", state="hidden", timeout=15000)
        assert page.is_visible("#text-editor-panel"), "editor panel lost after calculator stop"
        assert page.is_visible("#file-manager-panel"), "file manager panel lost after calculator stop"
        page.fill("#text-editor-path", "fault-matrix-note.txt")
        page.click("#text-editor-new")
        wait_text(page, "#text-editor-result", "已建立空白文件")
        page.fill("#text-editor-content", "cross-app fault check")
        page.click("#text-editor-save")
        wait_text(page, "#message", "已保存")
        page.click("#file-manager-list")
        wait_text(page, "#file-manager-result", "fault-matrix-note.txt")
        wait_text(page, "#files", "demo-a-acceptance-renamed.txt")
        launch_app(page, "engineering-calculator", "#calculator-panel")
        log("cross_app_fault_matrix")

        # Manual checkpoint publishes a verified generation.
        focus_capsule(page, "checkpoint-panel")
        page.click("#checkpoint-save")
        wait_text(page, "#message", "Checkpoint generation")
        log("checkpoint_manual_save")

        # Settings truthfulness: provider key disabled, placeholders explicit,
        # clean root reports no legacy workspace.
        page.click("#settings-open")
        page.wait_for_selector("#settings-panel", state="visible", timeout=15000)
        wait_text(page, "#legacy-import-status", "未偵測到")
        assert page.is_disabled("#provider-key")
        wait_text(page, "#consent-summary", "目前有效同意：0 筆")
        # Theme profile switch measurably re-skins the page (light -> default).
        page.select_option("#ui-profile-select", "light")
        assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(244, 246, 251)"
        page.select_option("#ui-profile-select", "default")
        assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(11, 18, 32)"
        log("ui_profile_light_switch")
        settings_text = page.inner_text("#settings-panel")
        assert "尚未實作" not in settings_text
        log("settings_truthfulness")

        # Recovery enrollment through the UI (code shown once, never printed).
        page.fill("#recovery-current-password", PASSWORD)
        page.click("#recovery-enroll")
        page.wait_for_selector("#recovery-code-display", state="visible", timeout=15000)
        recovery_code = page.inner_text("#recovery-code-display").strip()
        assert recovery_code.startswith("MSR1-"), "recovery code display missing"
        page.click("#recovery-code-ack")
        page.wait_for_selector("#recovery-code-display", state="hidden", timeout=15000)
        log("recovery_enroll_ui")

        # Conversation dock: grant a chat consent, then a denied send renders
        # a system entry (no credential is configured in this scenario).
        page.fill("#consent-purpose", "conv-e2e")
        page.click("#consent-grant")
        wait_text(page, "#settings-message", "同意已建立")
        page.click("#settings-close")
        # The conversation surface is open after login; close and recall it.
        if page.is_visible("#conversation-dock"):
            page.click("#conversation-toggle")
            page.wait_for_selector("#conversation-dock", state="hidden", timeout=15000)
        page.click("#conversation-toggle")
        page.wait_for_selector("#conversation-dock", state="visible", timeout=15000)
        page.fill("#conversation-input", "hello from conversation")
        page.click("#conversation-send")
        wait_text(page, "#conversation-list", "credential_unavailable")
        page.wait_for_selector(".convo-entry.convo-user", state="visible", timeout=15000)
        page.wait_for_selector(".convo-entry.convo-ai", state="visible", timeout=15000)
        log("conversation_denied_send_entry")

        # SystemTray is a separate surface: open, live status, close restores focus.
        page.click("#tray-open")
        page.wait_for_selector("#system-tray", state="visible", timeout=15000)
        wait_text(page, "#tray-status-list", "Host 狀態")
        page.click("#tray-close")
        page.wait_for_selector("#system-tray", state="hidden", timeout=15000)
        assert page.evaluate("document.activeElement && document.activeElement.id") == "tray-open"
        log("system_tray_open_close_focus_restore")
        # Logout (confirm dialog auto-accepted) returns to the locked shell.
        page.click("#logout")
        page.wait_for_selector("#auth-panel", state="visible", timeout=15000)
        assert page.is_hidden("#app-shell")
        assert page.input_value("#text-editor-content") == ""
        log("logout_locks_shell")

        # Recovery reset through the UI: old password fails, new succeeds.
        page.click("#recovery-open")
        page.wait_for_selector("#recovery-reset-form", state="visible", timeout=15000)
        page.fill("#recovery-reset-code", recovery_code)
        page.fill("#recovery-new-password", NEW_PASSWORD)
        page.click("#recovery-reset-form button[type=submit]")
        wait_text(page, "#auth-error", "密碼已重設")
        page.fill("#login-password", PASSWORD)
        page.click("#login-form button[type=submit]")
        wait_text(page, "#auth-error", "登入失敗")
        login(page, NEW_PASSWORD)
        log("recovery_reset_ui_old_fails_new_succeeds")

        # Renamed document content is intact before restart.
        launch_app(page, "text-editor", "#text-editor-panel")
        page.fill("#text-editor-path", "demo-a-acceptance-renamed.txt")
        page.click("#text-editor-open")
        wait_value(page, "#text-editor-content", MARKER)
        log("renamed_document_content_before_restart")

        # ContextDock: selecting the renamed workspace file exposes its actions;
        # adding it to the conversation creates a pending attachment (not sent),
        # and a folder drag-drop of the same file does not duplicate it.
        focus_capsule(page, "workspace-panel")
        page.locator("#files button", has_text="demo-a-acceptance-renamed.txt").first.click()
        page.wait_for_selector("#context-dock", state="visible", timeout=15000)
        wait_text(page, "#context-dock-label", "demo-a-acceptance-renamed.txt")
        page.click("#context-add-attachment")
        page.wait_for_selector("#conversation-dock", state="visible", timeout=15000)
        wait_text(page, "#pending-attachments", "demo-a-acceptance-renamed.txt")
        page.click("#start-open")
        page.wait_for_selector("#start-folder", state="visible", timeout=15000)
        wait_text(page, "#start-files", "demo-a-acceptance-renamed.txt")
        page.evaluate(
            "(name) => { const chip = [...document.querySelectorAll('#start-files .folder-file-chip')]"
            ".find(b => b.textContent.includes(name));"
            " const dock = document.getElementById('conversation-dock');"
            " const dt = new DataTransfer();"
            " chip.dispatchEvent(new DragEvent('dragstart', {bubbles: true, cancelable: true, dataTransfer: dt}));"
            " dock.dispatchEvent(new DragEvent('dragover', {bubbles: true, cancelable: true, dataTransfer: dt}));"
            " dock.dispatchEvent(new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: dt}));"
            " chip.dispatchEvent(new DragEvent('dragend', {bubbles: true, dataTransfer: dt})); }",
            "demo-a-acceptance-renamed.txt",
        )
        page.wait_for_timeout(400)
        assert page.locator("#pending-attachments .pending-chip").count() == 1
        page.click("#start-close")
        page.locator("#pending-attachments .pending-chip button").first.click()
        page.wait_for_timeout(300)
        assert page.locator("#pending-attachments .pending-chip").count() == 0
        wait_text(page, "#files", "demo-a-acceptance-renamed.txt")
        log("context_dock_and_folder_handoff")

        # Clean UI shutdown -> process exit 0.
        open_tray(page)
        page.click("#shutdown")
        rc = proc.wait(timeout=30)
        assert rc == 0, f"clean shutdown exit {rc}"
        log("ui_shutdown_exit_0")
        context.close()
    finally:
        if proc.poll() is None:
            stop_server(proc, expect_exit_zero=False)

    # Restart on the same root: locked, login again, data + checkpoint intact.
    port2 = free_port()
    proc2 = start_server(root, port2)
    try:
        context = browser.new_context()
        page = context.new_page()
        page.on("dialog", dialogs.handle)
        page.goto(f"http://127.0.0.1:{port2}/", wait_until="networkidle")
        page.wait_for_selector("#login-form", state="visible", timeout=15000)
        assert page.is_hidden("#app-shell")
        login(page, NEW_PASSWORD)
        checkpoint_status = wait_text(page, "#checkpoint-status", "Generation")
        launch_app(page, "text-editor", "#text-editor-panel")
        page.fill("#text-editor-path", "demo-a-acceptance-renamed.txt")
        page.click("#text-editor-open")
        wait_value(page, "#text-editor-content", MARKER)
        log("restart_locked_login_checkpoint_and_content_intact")
        open_tray(page)
        page.click("#shutdown")
        rc = proc2.wait(timeout=30)
        assert rc == 0, f"second shutdown exit {rc}"
        log("second_ui_shutdown_exit_0")
        context.close()
    finally:
        if proc2.poll() is None:
            stop_server(proc2, expect_exit_zero=False)


def scenario_legacy_root(browser, base_root: Path) -> None:
    root = base_root / "legacy-state"
    # Create the data root itself first with private mode: the DemoHost
    # refuses a state root without 0700 permissions, and mkdir(parents=True)
    # would create intermediate parents with umask-derived modes.
    root.mkdir(parents=True, mode=0o700)
    legacy = root / "workspace"
    (legacy / "docs").mkdir(parents=True, mode=0o700)
    (legacy / "docs" / "legacy-note.txt").write_bytes(b"legacy e2e content")
    (root / "checkpoints").mkdir(mode=0o700)
    (root / "checkpoints" / "legacy.marker").write_bytes(b"legacy checkpoint marker")
    source_before = (legacy / "docs" / "legacy-note.txt").read_bytes()

    port = free_port()
    proc = start_server(root, port)
    dialogs = Dialogs()
    try:
        context = browser.new_context()
        page = context.new_page()
        page.on("dialog", dialogs.handle)
        page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
        register_and_login(page)
        page.click("#settings-open")
        wait_text(page, "#legacy-import-status", "偵測到舊工作區")
        page.click("#legacy-import-preview")
        wait_text(page, "#legacy-import-summary", "預覽完成")
        assert page.is_enabled("#legacy-import-run")
        page.click("#legacy-import-run")
        wait_text(page, "#legacy-import-summary", "匯入完成")
        summary = page.inner_text("#legacy-import-summary")
        match = re.search(r"legacy-imports/(legacy-[0-9a-f]+)", summary)
        assert match, f"destination not in summary: {summary!r}"
        import_id = match.group(1)
        log("legacy_import_preview_and_run_ui")

        page.click("#settings-close")
        page.wait_for_selector("#settings-panel", state="hidden", timeout=15000)
        launch_app(page, "file-manager", "#file-manager-panel")
        page.fill("#file-manager-path", "")
        page.click("#file-manager-list")
        wait_text(page, "#file-manager-result", "legacy-imports")
        launch_app(page, "text-editor", "#text-editor-panel")
        page.fill(
            "#text-editor-path",
            f"legacy-imports/{import_id}/docs/legacy-note.txt",
        )
        page.click("#text-editor-open")
        wait_value(page, "#text-editor-content", "legacy e2e content")
        log("legacy_imported_file_readable_in_editor")

        # Cancel flow on a fresh preview publishes nothing new.
        page.click("#settings-open")
        wait_text(page, "#legacy-import-status", "偵測到舊工作區")
        page.click("#legacy-import-preview")
        page.wait_for_selector("#legacy-import-run", state="visible", timeout=15000)
        wait_enabled(page, "#legacy-import-run")
        page.click("#legacy-import-cancel")
        wait_text(page, "#legacy-import-status", "已取消預覽")
        assert page.is_disabled("#legacy-import-run")
        log("legacy_import_cancel_ui")

        page.click("#settings-close")
        open_tray(page)
        page.click("#shutdown")
        rc = proc.wait(timeout=30)
        assert rc == 0, f"legacy scenario shutdown exit {rc}"
        context.close()
    finally:
        if proc.poll() is None:
            stop_server(proc, expect_exit_zero=False)

    # On-disk invariants: source copy untouched, checkpoint marker not imported.
    assert (legacy / "docs" / "legacy-note.txt").read_bytes() == source_before
    assert (root / "checkpoints" / "legacy.marker").read_bytes() == b"legacy checkpoint marker"
    profile_workspace = next((root / "profiles").glob("*/*/workspace"), None)
    assert profile_workspace is not None
    imported_names = [
        p.name for p in profile_workspace.rglob("*") if p.is_file()
    ]
    assert "legacy.marker" not in imported_names
    log("legacy_source_and_checkpoint_untouched_on_disk")


def scenario_consent_root(browser, base_root: Path) -> None:
    """Consent grant/revoke in the real UI; no credential is saved and the
    default (unconfigured) transport must fail closed, never call out."""
    root = base_root / "consent-state"
    root.mkdir(parents=True, mode=0o700)
    port = free_port()
    proc = start_server(root, port)
    dialogs = Dialogs()
    try:
        context = browser.new_context()
        page = context.new_page()
        page.on("dialog", dialogs.handle)
        page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
        register_and_login(page)
        page.click("#settings-open")
        page.wait_for_selector("#settings-panel", state="visible", timeout=15000)
        wait_text(page, "#consent-list", "尚無同意紀錄")
        page.fill("#consent-purpose", "e2e summary")
        page.click("#consent-grant")
        wait_text(page, "#settings-message", "同意已建立")
        wait_text(page, "#consent-list", "e2e summary")
        wait_text(page, "#consent-list", "active")
        log("consent_grant_ui")

        # Invoke without a saved credential is denied before any transport.
        page.fill("#provider-prompt", "hello provider")
        page.click("#provider-invoke")
        wait_text(page, "#settings-message", "credential_unavailable")
        log("consent_invoke_without_credential_denied")

        # Revoke the only consent; a subsequent invoke is denied as revoked.
        page.locator("#consent-list button", has_text="撤銷").first.click()
        wait_text(page, "#settings-message", "同意已撤銷")
        wait_text(page, "#consent-list", "revoked")
        page.fill("#provider-prompt", "hello again")
        page.click("#provider-invoke")
        wait_text(page, "#settings-message", "consent_revoked")
        assert page.is_disabled("#provider-write-confirm")
        log("consent_revoke_ui_then_invoke_denied")

        page.click("#settings-close")
        open_tray(page)
        page.click("#shutdown")
        rc = proc.wait(timeout=30)
        assert rc == 0, f"consent scenario shutdown exit {rc}"
        context.close()
    finally:
        if proc.poll() is None:
            stop_server(proc, expect_exit_zero=False)


def scenario_writeback_inprocess(browser, base_root: Path) -> None:
    """Full browser write-back flow against an in-process server wired with
    a fake vault (simulating the verified backend) and a fake transport.
    This verifies the real UI path; the underlying transport is fake."""
    import importlib.util
    import threading

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    spec = importlib.util.spec_from_file_location(
        "demo_test_helpers", REPO_ROOT / "tests" / "test_demo_server.py"
    )
    helpers = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helpers)
    from ui.server import DemoHTTPServer, Handler
    from runtime.provider_invocation import FakeEchoTransport
    from runtime.secret_store import SecretStore

    root = base_root / "writeback-state"
    root.mkdir(parents=True, mode=0o700)
    hosts = []

    def factory(snapshot):
        workspace_root = (
            root / "profiles" / snapshot.profile.profile_id
            / str(snapshot.profile.generation) / "workspace"
        )
        workspace_root.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        host = helpers.FakeHost(workspace_root)
        host.profile_id = snapshot.profile.profile_id
        host.profile_generation = snapshot.profile.generation
        hosts.append(host)
        return host

    store = SecretStore(
        backend=helpers.FakeProviderVault(),
        backend_name="freedesktop-secret-service",
    )
    httpd = DemoHTTPServer(
        ("127.0.0.1", 0), Handler, state_root=root, host_factory=factory,
        secret_store_factory=lambda: store, provider_transport=FakeEchoTransport(),
    )
    httpd.timeout = 2
    thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    dialogs = Dialogs()
    try:
        context = browser.new_context()
        page = context.new_page()
        page.on("dialog", dialogs.handle)
        page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
        register_and_login(page)
        page.click("#settings-open")
        page.wait_for_selector("#settings-panel", state="visible", timeout=15000)
        # Fake vault backend carries the verified name, so save is enabled.
        wait_enabled(page, "#provider-key")
        page.fill("#provider-key", "test-key-value-123")
        page.click("#provider-save")
        wait_text(page, "#settings-message", "憑證保存請求成功")
        page.fill("#consent-purpose", "wb-e2e")
        page.check("#consent-scope-write")
        page.click("#consent-grant")
        wait_text(page, "#settings-message", "同意已建立")
        page.fill("#provider-prompt", "Draft a reply")
        page.click("#provider-invoke")
        wait_text(page, "#provider-invoke-result", "fake provider")
        assert page.is_enabled("#provider-write-confirm")
        page.fill("#provider-write-path", "proposals/reply.txt")
        page.click("#provider-write-confirm")
        wait_text(page, "#settings-message", "提案已寫入")
        log("writeback_browser_invoke_confirm")

        page.click("#settings-close")
        page.wait_for_selector("#settings-panel", state="hidden", timeout=15000)
        # The in-process FakeHost exposes no launchable apps, so verify the
        # written file through the workspace capsule instead of the editor app.
        focus_capsule(page, "workspace-panel")
        wait_text(page, "#files", "proposals")
        page.locator("#files button", has_text="proposals").first.click()
        wait_text(page, "#files", "reply.txt")
        page.locator("#files button", has_text="reply.txt").first.click()
        wait_value(
            page, "#editor",
            "[fake provider:openai model=fake-echo/1] Echo (13 prompt chars, 0 context block(s))",
        )
        log("writeback_file_readable_in_editor")
        context.close()
    finally:
        httpd.shutdown()
        assert httpd.shutdown_and_release_instance_lock()
        thread.join(timeout=10)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="demo-browser-e2e")
    parser.add_argument("--root", default=None,
                        help="parent directory for fresh scenario roots (default: mkdtemp)")
    args = parser.parse_args(argv)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not installed; set PYTHONPATH to its location "
              "(e.g. a pip --target directory) or install it", file=sys.stderr)
        return 2
    base_root = Path(args.root) if args.root else Path(
        tempfile.mkdtemp(prefix="mainspace-e2e-")
    )
    base_root.mkdir(parents=True, exist_ok=True)
    print(f"E2E_ROOT {base_root}")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            version = browser.version
            print(f"E2E_BROWSER chromium {version}")
            scenario_clean_root(browser, base_root)
            scenario_legacy_root(browser, base_root)
            scenario_consent_root(browser, base_root)
            scenario_writeback_inprocess(browser, base_root)
        finally:
            browser.close()
    print("E2E_ALL_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
