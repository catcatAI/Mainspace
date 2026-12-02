"""Phase 5.5 應用識別（軟體層）：拖拽進來的應用之依賴推斷。

純軟體、無模型/硬體依賴。AI 建議不直接修改系統狀態。
從二進位/manifest 推斷人格家族與依賴，供 resmgr/顧問參考。
"""

from __future__ import annotations

import os
import re
import struct
from typing import Any

# 已知 DLL → 依賴類別
_DLL_CATEGORY = {
    "d3d11.dll": "graphics-d3d11",
    "d3d12.dll": "graphics-d3d12",
    "dxgi.dll": "graphics-dxgi",
    "opengl32.dll": "graphics-opengl",
    "vulkan-1.dll": "graphics-vulkan",
    "kernel32.dll": "core-win32",
    "ntdll.dll": "core-nt",
    "user32.dll": "ui-win32",
    "gdi32.dll": "graphics-gdi",
    "msvcp140.dll": "runtime-msvc",
    "vcruntime140.dll": "runtime-msvc",
    "steam_api64.dll": "steam",
    "libGL.so": "graphics-opengl",
    "libc.so": "core-posix",
}

_PERSONA_BY_EXT = {
    ".exe": "win32", ".dll": "win32", ".msi": "win32",
    ".so": "posix", ".elf": "posix",
    ".apk": "android",
    ".wasm": "wasm",
}

_PE_MAGIC = b"MZ"
_ELF_MAGIC = b"\x7fELF"


def detect_persona(path: str) -> str:
    """依副檔名與魔數推斷人格家族。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in _PERSONA_BY_EXT:
        return _PERSONA_BY_EXT[ext]
    try:
        with open(path, "rb") as f:
            head = f.read(4)
    except OSError:
        return "unknown"
    if head[:2] == _PE_MAGIC:
        return "win32"
    if head[:4] == _ELF_MAGIC:
        return "posix"
    return "unknown"


def scan_imports(path: str) -> list[str]:
    """輕量掃描二進位中的已知 DLL 名稱（regex，非完整 PE 解析）。"""
    found = set()
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return []
    # scan for known dll/so names
    text = data.decode("latin-1", errors="ignore")
    for name in _DLL_CATEGORY:
        if name.lower() in text.lower():
            found.add(name)
    # also regex for *.dll
    for m in re.finditer(r"[\w\-]+\.dll", text, re.IGNORECASE):
        found.add(m.group(0))
    return sorted(found)


def infer_dependencies(imports: list[str]) -> list[str]:
    """依 import 清單推斷依賴類別（去重、排序）。"""
    cats = set()
    for imp in imports:
        key = imp.lower()
        if key in _DLL_CATEGORY:
            cats.add(_DLL_CATEGORY[key])
        else:
            # generic
            if key.endswith(".dll"):
                cats.add("win32-dll")
            elif key.endswith(".so"):
                cats.add("posix-so")
    return sorted(cats)


def identify_app(path: str, manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    """識別拖拽進來的應用，回傳人格、依賴、信任等級（建議，非決策）。"""
    manifest = manifest or {}
    persona = manifest.get("persona") or detect_persona(path)
    imports = scan_imports(path) if os.path.isfile(path) else []
    deps = infer_dependencies(imports)
    # trust tier: signed? manifest-declared? default untrusted
    trust = manifest.get("trust_tier", "untrusted")
    name = manifest.get("name") or os.path.basename(path)
    size = 0
    try:
        size = os.path.getsize(path)
    except OSError:
        pass
    return {
        "name": name,
        "path": path,
        "persona": persona,
        "imports": imports,
        "dependencies": deps,
        "trust_tier": trust,
        "size_bytes": size,
        "note": "AI 建議，非決策；需 resmgr/使用者確認後才影響系統狀態。",
    }


__all__ = ["detect_persona", "scan_imports", "infer_dependencies", "identify_app"]