#!/usr/bin/env python3
"""Check that this checkout can actually start the GUI, before launching it.

`pip install -r requirements.txt` succeeding does not mean the app starts: the
dependency set, the frontend bundle, the data directories and each engine's
venv are checked separately at runtime, and a missing piece shows up as a
traceback after the browser has already opened.

Run this from the GUI environment (venv/Scripts/python.exe on Windows).
Exit code 0 means every check that must pass did pass.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
REQUIRED = ["fastapi", "uvicorn", "toml", "psutil", "pandas", "PIL", "httpx", "aiohttp", "multipart"]
TIER1 = {"kohya": "kohya", "ai-toolkit": "ai_toolkit", "kohaku-moss": "kohaku-moss"}


def ok(label: str, detail: str = "") -> None:
    print(f"  [ok]   {label}{(' — ' + detail) if detail else ''}")


def warn(label: str, detail: str = "") -> None:
    print(f"  [warn] {label}{(' — ' + detail) if detail else ''}")


def bad(label: str, detail: str = "") -> None:
    print(f"  [FAIL] {label}{(' — ' + detail) if detail else ''}")


def check_python() -> bool:
    print("Python")
    major, minor = sys.version_info[:2]
    exe = sys.executable
    if (major, minor) >= (3, 10):
        ok(f"interpreter {major}.{minor}", exe)
        return True
    bad(f"interpreter {major}.{minor}", "need 3.10+")
    return False


def check_modules() -> bool:
    print("GUI dependencies")
    missing = [name for name in REQUIRED if importlib.util.find_spec(name) is None]
    if missing:
        bad("missing packages", ", ".join(missing))
        print("         install with: pip install -r requirements.txt")
        return False
    ok(f"{len(REQUIRED)} required packages importable")
    return True


def check_frontend() -> bool:
    print("Frontend bundle")
    dist = ROOT / "frontend" / "dist" / "index.html"
    if dist.is_file():
        ok("frontend/dist present")
        return True
    bad("frontend/dist missing", "the API would serve no UI")
    print("         build with: cd frontend && npm ci && npm run build")
    return False


def check_directories() -> bool:
    print("Data directories")
    missing = [name for name in ("config/autosave", "logs") if not (ROOT / name).is_dir()]
    if missing:
        # gui.py creates these itself, so this is informational only.
        warn("will be created on first start", ", ".join(missing))
    else:
        ok("config/autosave, logs")
    return True


def check_engines() -> bool:
    print("Training engines (tier 1)")
    lock_path = ROOT / "config" / "upstream-lock.json"
    if not lock_path.is_file():
        warn("no config/upstream-lock.json", "engine pins fall back to their manifests")
    for engine, directory in TIER1.items():
        state_file = ROOT / "extensions" / directory / "install_state.json"
        if not state_file.is_file():
            warn(f"{engine} not installed", f"run: python scripts/cli/bootstrap.py --engines {engine}")
            continue
        try:
            data = json.loads(state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            bad(f"{engine} state unreadable", str(state_file))
            continue
        state = str(data.get("state") or "?")
        if state == "ready":
            ok(f"{engine} ready")
        else:
            warn(f"{engine} {state}", str(data.get("reason") or "")[:80])
    return True


def check_conflicts() -> bool:
    """Paths that silently shadow a working install."""
    print("Environment")
    problems = False
    if os.environ.get("PYTHONPATH"):
        warn("PYTHONPATH is set", os.environ["PYTHONPATH"])
    if (ROOT / "python" / "python.exe").is_file() and (ROOT / "venv").is_dir():
        warn("both python/ and venv/ exist", "run_gui_source.bat prefers venv/")
    if not problems:
        ok("no shadowing detected")
    return True


def main() -> int:
    print(f"Next-Trainer startup check\n  root: {ROOT}\n")
    results = [
        check_python(),
        check_modules(),
        check_frontend(),
        check_directories(),
        check_engines(),
        check_conflicts(),
    ]
    print("")
    if all(results):
        print("Ready. Start with: run_gui.bat  (or: python gui.py)")
        return 0
    print("Not ready; fix the [FAIL] items above.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
