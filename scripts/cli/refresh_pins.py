#!/usr/bin/env python3
"""Inspect and advance the upstream backend lock (``config/upstream-lock.json``).

The lock is the single source of truth for which upstream revision each tier-1
training backend installs from. ``bootstrap`` reads it by default, so a fresh
clone is reproducible; ``--latest`` is the explicit path that moves it forward.

Subcommands
-----------
``--check``      compare the lock against each upstream's default-branch HEAD
``--latest``     resolve upstream HEAD, install, and only then append to history
``--rollback``   move an engine back to the previous entry in ``history``
``--show``       print the current lock (default)

Nothing here writes the lock until an install has been *verified*: a failed or
interrupted install leaves the lock exactly as it was, so ``--rollback`` never
has to undo a half-applied bump.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

LOCK_RELATIVE = Path("config") / "upstream-lock.json"

# Tier-1 engines this fork installs, in install order.
TIER1 = ("kohya", "ai-toolkit", "kohaku-moss")


def find_project_root(start: Path | None = None) -> Path:
    candidates = [start or Path.cwd(), Path(__file__).resolve().parent.parent.parent]
    for base in candidates:
        root = base.resolve()
        if (root / "gui.py").is_file() and (root / LOCK_RELATIVE).is_file():
            return root
    raise SystemExit(
        "Cannot locate Next-Trainer project root (need gui.py and config/upstream-lock.json). "
        "Run from the repo directory or pass --project-root."
    )


def load_lock(project_root: Path) -> dict:
    path = project_root / LOCK_RELATIVE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Cannot read {path}: {exc}") from exc
    if not isinstance(data.get("engines"), dict):
        raise SystemExit(f"{path} has no 'engines' object.")
    return data


def save_lock(project_root: Path, data: dict) -> None:
    path = project_root / LOCK_RELATIVE
    data["updated_at"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    temporary = path.with_suffix(".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def resolve_head(github_url: str, log=print) -> str | None:
    """Return the default-branch HEAD sha for an upstream, or None if unreachable."""
    try:
        result = subprocess.run(
            ["git", "ls-remote", github_url, "HEAD"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log(f"  [warn] cannot reach {github_url}: {exc}")
        return None
    if result.returncode != 0:
        detail = (result.stderr or "").strip().splitlines()
        log(f"  [warn] cannot reach {github_url}: {detail[-1] if detail else 'exit ' + str(result.returncode)}")
        return None
    for line in result.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "HEAD":
            return parts[0]
    return None


def cmd_show(project_root: Path, _args) -> int:
    data = load_lock(project_root)
    print(f"Lock file : {project_root / LOCK_RELATIVE}")
    print(f"Updated   : {data.get('updated_at', '?')}")
    print("")
    print(f"{'engine':<14} {'pin':<42} {'python':<8} {'torch':<16} source")
    for name in TIER1:
        engine = data["engines"].get(name)
        if not engine:
            print(f"{name:<14} {'(missing)':<42}")
            continue
        print(
            f"{name:<14} {engine.get('pin', ''):<42} {engine.get('python', ''):<8} "
            f"{engine.get('torch', ''):<16} {engine.get('source', '')}"
        )
    return 0


def cmd_check(project_root: Path, args) -> int:
    data = load_lock(project_root)
    print(f"Lock file : {project_root / LOCK_RELATIVE}")
    print("")
    behind = 0
    for name in TIER1:
        engine = data["engines"].get(name)
        if not engine:
            continue
        current = engine.get("pin", "")
        head = resolve_head(engine["github"], log=print) if not args.offline else None
        if args.offline:
            print(f"{name:<14} pinned {current} (offline; upstream not queried)")
            continue
        if head is None:
            print(f"{name:<14} pinned {current}  [upstream unreachable]")
            continue
        if head == current:
            print(f"{name:<14} pinned {current}  [up to date]")
        else:
            behind += 1
            print(f"{name:<14} pinned {current}  [upstream HEAD {head}]")
            if engine.get("source") == "vendored":
                print(f"{'':<14} note: vendored tree; run bootstrap --re-vendor {name} to refresh")
    print("")
    if args.offline:
        print("Offline: no upstream comparison performed.")
        return 0
    print(f"{behind} engine(s) differ from upstream HEAD. Run --latest to advance, or --rollback to step back.")
    return 0


def _append_history(data: dict, engine: str, old: str | None, new: str, reason: str) -> None:
    data.setdefault("history", []).append({
        "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "engine": engine,
        "from": old,
        "to": new,
        "reason": reason,
    })


def cmd_latest(project_root: Path, args) -> int:
    """Resolve upstream HEAD, run the install, and only commit the lock on success."""
    import bootstrap  # noqa: E402 - sibling module resolved via sys.path

    data = load_lock(project_root)
    targets = [args.engine] if args.engine else [n for n in TIER1 if args.engines is None or n in args.engines]
    planned: list[tuple[str, str | None, str]] = []
    unlock: list[str] = []

    for name in targets:
        engine = data["engines"].get(name)
        if not engine:
            print(f"[skip] {name}: not a tier-1 engine")
            continue
        old = engine.get("pin") or None
        head = resolve_head(engine["github"], log=print)
        if head is None:
            print(f"[skip] {name}: upstream unreachable, keeping {old}")
            continue
        if head == old:
            print(f"[skip] {name}: already at {head}")
            continue
        planned.append((name, old, head))
        if engine.get("source") == "vendored":
            unlock.append(name)

    if not planned:
        print("Nothing to advance.")
        return 0

    print("")
    for name, old, new in planned:
        print(f"advance {name}: {old} -> {new}")

    if unlock and not args.re_vendor:
        for name in unlock:
            print(
                f"\n[warn] {name} is vendored in-tree; the lock pin can be advanced but the source "
                f"tree is not fetched automatically. Re-run with --re-vendor {name} to refresh it."
            )
        if not args.force:
            print("Aborting before install: nothing was changed.")
            print("Re-run with --force to advance the pin anyway, or --re-vendor to refresh the tree.")
            return 1

    if args.dry_run:
        print("\n[dry-run] Lock and environments unchanged.")
        return 0

    for name, _old, new in planned:
        print(f"\n=== installing {name} at {new} ===")
        code = bootstrap.install_engine(project_root, name, pinned_commit=new, log=print)
        if code != 0:
            print(f"\n[abort] {name} failed to install; the lock is unchanged so the previous pin stays valid.")
            return code

    for name, old, new in planned:
        data["engines"][name]["pin"] = new
        data["engines"][name]["resolved_at"] = datetime.now(timezone.utc).astimezone().date().isoformat()
        _append_history(data, name, old, new, args.reason or "refresh --latest")
    save_lock(project_root, data)
    print(f"\nLock advanced for: {', '.join(n for n, _o, _n in planned)}")
    print(f"Rollback with: python scripts/cli/refresh_pins.py --rollback <engine>")
    return 0


def cmd_rollback(project_root: Path, args) -> int:
    import bootstrap  # noqa: E402 - sibling module resolved via sys.path

    data = load_lock(project_root)
    names = [args.engine] if args.engine else list(TIER1)
    restored = 0

    for name in names:
        engine = data["engines"].get(name)
        if not engine:
            print(f"[skip] {name}: not a tier-1 engine")
            continue
        entries = [e for e in data.get("history", []) if e.get("engine") == name]
        if len(entries) < 2:
            print(f"[skip] {name}: no earlier pin recorded")
            continue
        previous = entries[-2]["to"]
        current = engine.get("pin")
        if previous == current:
            print(f"[skip] {name}: already at {previous}")
            continue
        print(f"rollback {name}: {current} -> {previous}")
        if args.dry_run:
            restored += 1
            continue
        code = bootstrap.install_engine(project_root, name, pinned_commit=previous, log=print)
        if code != 0:
            print(f"[abort] {name} failed to reinstall at {previous}; lock unchanged.")
            return code
        engine["pin"] = previous
        _append_history(data, name, current, previous, args.reason or "rollback")
        restored += 1

    if not restored:
        print("Nothing to roll back.")
        return 0
    if args.dry_run:
        print("\n[dry-run] Lock and environments unchanged.")
        return 0
    save_lock(project_root, data)
    print(f"\nRolled back: {restored} engine(s). Lock updated.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Inspect and advance the tier-1 upstream backend lock.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  refresh_pins.py --check                 # how far behind upstream am I?\n"
            "  refresh_pins.py --latest --engines kohya ai-toolkit\n"
            "  refresh_pins.py --rollback ai-toolkit\n"
        ),
    )
    parser.add_argument("--project-root", type=Path, default=None, help="Next-Trainer root (default: auto-detect)")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="Compare the lock against upstream default-branch HEAD")
    action.add_argument("--latest", action="store_true", help="Advance the lock to upstream HEAD (installs first)")
    action.add_argument("--rollback", action="store_true", help="Restore each engine's previous pin")
    action.add_argument("--show", action="store_true", help="Print the current lock (default)")

    parser.add_argument("--engine", default="", help="Act on a single engine (kohya / ai-toolkit / kohaku-moss)")
    parser.add_argument("--engines", nargs="+", default=None, help="Restrict --latest to these engines")
    parser.add_argument("--offline", action="store_true", help="Do not query upstream (--check only)")
    parser.add_argument("--dry-run", action="store_true", help="Print what would happen; change nothing")
    parser.add_argument("--force", action="store_true", help="Advance a vendored engine's pin without re-vendoring")
    parser.add_argument("--re-vendor", default="", metavar="ENGINE", help="Refresh a vendored engine's source tree")
    parser.add_argument("--reason", default="", help="Recorded in history")
    args = parser.parse_args(argv)

    project_root = (args.project_root or find_project_root()).resolve()
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    if args.check:
        return cmd_check(project_root, args)
    if args.latest:
        return cmd_latest(project_root, args)
    if args.rollback:
        return cmd_rollback(project_root, args)
    return cmd_show(project_root, args)


if __name__ == "__main__":
    raise SystemExit(main())
