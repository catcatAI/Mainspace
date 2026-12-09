#!/usr/bin/env python3
"""Crash recovery check: kill the demo server like a power cut, then recover.

Steps
1. Start the demo on a fresh private root and register an account.
2. Save a text-editor document and start the calculator (app leases active).
3. SIGKILL the server (no drain, no cleanup) and check the runtime lock record
   is still on disk.
4. Start a second server on the same root. It must reclaim the lock without any
   manual delete, log in with the same account, and show the saved document and
   a working calculator.

Run: PYTHONPATH=/tmp/opencode/pw python3 scripts/crash-recovery-check.py
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "crash-recovery-strong"
DOC = "power-cut-note.txt"
CONTENT = "written before the power cut"


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def start(data_root: Path, port: int, servers: list) -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, "ui/server.py", "--root", str(data_root), "--port", str(port)],
        cwd=ROOT, env={**os.environ, "PYTHONPATH": "."},
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    servers.append(proc)
    deadline = time.time() + 45
    while time.time() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            return proc
        except OSError:
            if proc.poll() is not None:
                raise SystemExit(f"server exited early: {proc.stderr.read()[:400]}")
            time.sleep(0.25)
    raise SystemExit("server did not listen")


def wait_text(page, selector: str, needle: str, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    last = ""
    while time.time() < deadline:
        last = page.inner_text(selector)
        if needle in last:
            return
        page.wait_for_timeout(200)
    raise AssertionError(f"{selector} never showed {needle!r}; last={last!r}")


def register(page, port: int) -> None:
    page.goto(f"http://127.0.0.1:{port}/")
    page.wait_for_selector("#register-form", state="visible", timeout=20000)
    page.fill("#register-name", "Crash Recovery")
    page.fill("#register-password", PASSWORD)
    page.click("#register-form button[type=submit]")
    page.wait_for_selector("#login-form", state="visible", timeout=20000)
    page.fill("#login-password", PASSWORD)
    page.click("#login-form button[type=submit]")
    page.wait_for_selector("#app-shell", state="visible", timeout=30000)


def login(page, port: int) -> None:
    page.goto(f"http://127.0.0.1:{port}/")
    page.wait_for_selector("#login-form", state="visible", timeout=20000)
    page.fill("#login-password", PASSWORD)
    page.click("#login-form button[type=submit]")
    page.wait_for_selector("#app-shell", state="visible", timeout=30000)


def launch(page, app_id: str, panel: str) -> None:
    page.click(f"#apps button[data-app-id$='{app_id}']")
    page.wait_for_selector(panel, state="visible", timeout=20000)


def main() -> int:
    from playwright.sync_api import sync_playwright

    work = Path(tempfile.mkdtemp(prefix="ms-crash-"))
    data_root = work / "state"
    data_root.mkdir(mode=0o700)
    port = free_port()
    servers = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            first = start(data_root, port, servers)
            register(page, port)
            print("PASS  first run: registered and logged in")

            launch(page, "text-editor", "#text-editor-panel")
            page.fill("#text-editor-path", DOC)
            page.click("#text-editor-new")
            wait_text(page, "#text-editor-result", "已建立空白文件")
            page.fill("#text-editor-content", CONTENT)
            page.click("#text-editor-save")
            wait_text(page, "#message", "已保存")
            launch(page, "engineering-calculator", "#calculator-panel")
            print("PASS  saved a document and started the calculator")

            first.send_signal(signal.SIGKILL)
            first.wait(timeout=20)
            lock_path = data_root / "runtime" / "runtime.lock"
            if not lock_path.is_file():
                raise AssertionError("expected the lock record to survive the kill")
            record = json.loads(lock_path.read_text(encoding="utf-8"))
            print(f"PASS  power-cut stand-in: SIGKILL left the lock record (pid {record['pid']})")

            second = start(data_root, port, servers)
            page2 = browser.new_page()
            login(page2, port)
            print("PASS  restart: login succeeded with no manual lock removal")

            launch(page2, "file-manager", "#file-manager-panel")
            page2.fill("#file-manager-path", "")
            page2.click("#file-manager-list")
            wait_text(page2, "#file-manager-result", DOC)
            launch(page2, "text-editor", "#text-editor-panel")
            page2.fill("#text-editor-path", DOC)
            page2.click("#text-editor-open")
            restored = ""
            deadline = time.time() + 20
            while time.time() < deadline:
                restored = page2.input_value("#text-editor-content")
                if restored == CONTENT:
                    break
                page2.wait_for_timeout(200)
            assert restored == CONTENT, f"document content changed: {restored!r}"
            print("PASS  the saved document came back with identical content")

            launch(page2, "engineering-calculator", "#calculator-panel")
            page2.fill("#calculator-args", "10,9.81")
            page2.click("#calculator-run")
            wait_text(page2, "#calculator-result", "98.1")
            print("PASS  apps still launch and run after recovery")

            events = (data_root / "runtime" / "events.jsonl").read_text(encoding="utf-8")
            assert "runtime.lock_reclaimed" in events, "recovery was not recorded"
            print("PASS  recovery is recorded in runtime/events.jsonl")

            second.send_signal(signal.SIGTERM)
            code = second.wait(timeout=30)
            assert code == 0, f"SIGTERM exit {code}"
            assert not (data_root / "runtime" / "runtime.lock").exists(), "clean stop kept the lock"
            print("PASS  SIGTERM exit 0 and the lock was released")
            browser.close()
        print("crash recovery: PASS")
        return 0
    finally:
        # A failed assertion must not leave a live server on a deleted root.
        for proc in servers:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
