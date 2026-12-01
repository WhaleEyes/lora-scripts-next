#!/usr/bin/env python3
"""Install any subset of the tier-1 training backends on a fresh clone.

One entry point, so a new machine needs: clone the fork, run this. Every engine
is installed into its own uv-managed interpreter under ``extensions/<id>/``
because their torch pins are mutually exclusive:

============  ========  ================  ==========================
engine        python    torch             why it cannot share
============  ========  ================  ==========================
kohya         3.10      ``2.7.0+cu128``   pins ``transformers==5.17.0``
ai-toolkit    3.11      ``2.13.0+cu130``  pins ``lycoris-lora==1.8.3``
kohaku-moss   3.12      ``>=2.13,<2.15``  needs ``lycoris-lora>=4.1.3``
============  ========  ================  ==========================

The upstream revision each engine installs comes from
``config/upstream-lock.json`` by default (reproducible). ``--latest`` resolves
each upstream's default-branch HEAD first; the lock is only rewritten after the
install verifies, so a failed bump leaves ``--rollback`` a clean predecessor.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

UV_INSTALL_URL = "https://docs.astral.sh/uv/getting-started/installation/"
LOCK_RELATIVE = Path("config") / "upstream-lock.json"

TIER1 = ("kohya", "ai-toolkit", "kohaku-moss")

# Extension directory names are not always the engine id (kohaku-moss -> kohaku-moss).
EXTENSION_DIR = {
    "kohya": "kohya",
    "ai-toolkit": "ai_toolkit",
    "kohaku-moss": "kohaku-moss",
}


def _uv_exe_name() -> str:
    return "uv.exe" if sys.platform == "win32" else "uv"


def _uv_bin_dir_candidates() -> list[Path]:
    base = Path(sys.executable).resolve().parent
    candidates = [base]
    candidates.append(base / ("Scripts" if sys.platform == "win32" else "bin"))
    if sys.platform != "win32":
        candidates.append(base.parent / "bin")
    return candidates


def ensure_uv(log) -> str:
    """Return a usable ``uv``, bootstrapping it through the current Python."""
    found = shutil.which("uv")
    if found:
        return found
    for directory in _uv_bin_dir_candidates():
        exe = directory / _uv_exe_name()
        if exe.is_file():
            os.environ["PATH"] = str(directory) + os.pathsep + os.environ.get("PATH", "")
            return str(exe)

    log("uv not found in PATH; bootstrapping it with the current Python ...")

    def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        log("  $ " + " ".join(cmd))
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")

    if run([sys.executable, "-m", "pip", "--version"]).returncode != 0:
        if run([sys.executable, "-m", "ensurepip", "--upgrade"]).returncode != 0:
            raise SystemExit(f"uv is required but missing and pip cannot be bootstrapped. Install uv: {UV_INSTALL_URL}")
    result = run([sys.executable, "-m", "pip", "install", "-U", "uv"])
    if result.returncode != 0:
        for stream in (result.stdout, result.stderr):
            if stream:
                log(stream)
        raise SystemExit(f"Failed to install uv. Install it manually: {UV_INSTALL_URL}")
    for directory in _uv_bin_dir_candidates():
        exe = directory / _uv_exe_name()
        if exe.is_file():
            os.environ["PATH"] = str(directory) + os.pathsep + os.environ.get("PATH", "")
            log(f"uv installed: {exe}")
            return str(exe)
    found = shutil.which("uv")
    if found:
        return found
    raise SystemExit(f"uv was installed but is not on PATH. Install it manually: {UV_INSTALL_URL}")


def find_project_root(start: Path | None = None) -> Path:
    candidates = [start or Path.cwd(), Path(__file__).resolve().parent.parent.parent]
    for base in candidates:
        root = base.resolve()
        if (root / "gui.py").is_file() and (root / "mikazuki" / "engines").is_dir():
            return root
    raise SystemExit(
        "Cannot locate the Next-Trainer project root (need gui.py and mikazuki/engines). "
        "Run from the repo directory or pass --project-root."
    )


def load_lock(project_root: Path) -> dict:
    path = project_root / LOCK_RELATIVE
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def pinned_commit(project_root: Path, engine: str) -> str:
    engine_lock = load_lock(project_root).get("engines", {}).get(engine) or {}
    return str(engine_lock.get("pin") or "")


@dataclass(frozen=True)
class EnginePlan:
    engine: str
    commit: str
    python: str
    cuda: str
    torch: str


def plan_for(project_root: Path, engine: str, pinned: str = "") -> EnginePlan:
    lock = load_lock(project_root).get("engines", {}).get(engine) or {}
    return EnginePlan(
        engine=engine,
        commit=pinned or str(lock.get("pin") or ""),
        python=str(lock.get("python") or ""),
        cuda=str(lock.get("cuda") or ""),
        torch=str(lock.get("torch") or ""),
    )


def venv_python(project_root: Path, engine: str) -> Path:
    base = project_root / "extensions" / EXTENSION_DIR[engine] / ".venv"
    return base / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def install_engine(project_root: Path, engine: str, *, pinned_commit_value: str = "",
                   pinned: str = "", dry_run: bool = False, log=print) -> int:
    """Install one engine and return a process exit code.

    ``pinned`` overrides the lock (used by ``refresh_pins --latest/--rollback``).
    """
    commit = pinned or pinned_commit(project_root, engine)
    plan = plan_for(project_root, engine, commit)

    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    os.chdir(project_root)

    from mikazuki.download_sources import DownloadSources

    sources = DownloadSources()

    log("")
    log(f"=== {engine} ===")
    log(f"  python : {plan.python or '?'}")
    log(f"  torch  : {plan.torch or '?'}")
    log(f"  cuda   : {plan.cuda or '?'}")
    log(f"  pin    : {plan.commit or '(vendored / manifest default)'}")

    if engine == "kohya":
        return _install_kohya(project_root, plan, sources, dry_run=dry_run, log=log)
    if engine == "ai-toolkit":
        return _install_ai_toolkit(project_root, plan, sources, dry_run=dry_run, log=log)
    if engine == "kohaku-moss":
        return _install_kohaku_moss(project_root, plan, sources, dry_run=dry_run, log=log)
    log(f"[error] unknown engine: {engine}")
    return 2


def _run_install_worker(project_root: Path, engine: str, plan: dict, log) -> int:
    """Run the engine's own install_worker, which owns state + audit.

    Re-implementing the command loop here would leave ``install_state.json``
    unwritten and the engine stuck at ``not_installed``, so every engine goes
    through the same worker the WebUI uses.
    """
    worker = project_root / "mikazuki" / "engines" / EXTENSION_DIR[engine] / "install_worker.py"
    if not worker.is_file():
        worker = project_root / "mikazuki" / "engines" / engine.replace("-", "_") / "install_worker.py"
    if not worker.is_file():
        log(f"  [error] install_worker.py not found for {engine}")
        return 2
    plan_path = project_root / "config" / "autosave" / f"bootstrap-{engine}.json"
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    command = [sys.executable, str(worker), str(project_root), str(plan_path), f"bootstrap-{engine}"]
    log("  $ " + " ".join(command))
    try:
        result = subprocess.run(command, text=True, encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as exc:
        log(f"  [error] {exc}")
        return 1
    finally:
        plan_path.unlink(missing_ok=True)
    return result.returncode


def _install_kohya(project_root: Path, plan: EnginePlan, sources, *, dry_run: bool, log) -> int:
    from mikazuki.engines.kohya.environment import install_commands
    from mikazuki.engines.kohya.extension_state import read_status
    from mikazuki.engines.kohya.settings import runtime

    os.chdir(project_root)  # kohya.settings.runtime() resolves from cwd
    rt = runtime()
    commands = install_commands(rt, sources)
    for command in commands:
        log("  $ " + " ".join(command))
    if dry_run:
        log("  [dry-run] no changes")
        return 0
    ensure_uv(log)
    code = _run_install_worker(project_root, "kohya", {"commands": commands, "repair": False, "target": "standalone"}, log)
    status = read_status(rt)
    log(f"  status : {status.get('state')} {status.get('reason') or ''}".rstrip())
    return code


def _install_ai_toolkit(project_root: Path, plan: EnginePlan, sources, *, dry_run: bool, log) -> int:
    from mikazuki.engines.ai_toolkit import environment as env
    from mikazuki.engines.ai_toolkit.extension_state import default_layout, read_extension_status
    from mikazuki.engines.ai_toolkit.manifest import UPSTREAM
    from mikazuki.engines.ai_toolkit.settings import resolve_install_source_root

    commit = plan.commit or UPSTREAM.get("commit") or ""
    # dry-run must not touch the network or the disk: allow_clone=False makes the
    # resolver report what it searched instead of cloning upstream.
    try:
        source_root = resolve_install_source_root(
            project_root, None, commit, allow_clone=not dry_run, log=log,
        )
    except ValueError as exc:
        if dry_run:
            log(f"  source : (not present; a real run would clone {UPSTREAM['github']} @ {commit})")
            log("  [dry-run] no changes")
            return 0
        log(f"  [error] {exc}")
        return 1
    layout = default_layout(project_root)
    plan_call = env.build_environment_install_plan(
        project_root, layout, source_root,
        dry_run=dry_run, source_commit=commit, cuda_extra=plan.cuda or "cu130",
        download_sources=sources,
    )
    log(f"  source : {source_root}")
    log(f"  venv   : {layout.venv_python}")
    if dry_run:
        log("  [dry-run] no changes")
        return 0
    ensure_uv(log)
    # install_environment owns write_install_state + audit, so call it directly
    # rather than re-running its command list.
    result = env.install_environment(plan_call, log)
    status = read_extension_status(layout)
    log(f"  status : {status.state} {status.reason or ''}".rstrip())
    if not result.ok:
        for err in result.errors:
            log(f"  [error] {err}")
        return 1
    return 0


def _install_kohaku_moss(project_root: Path, plan: EnginePlan, sources, *, dry_run: bool, log) -> int:
    from mikazuki.engines.kohaku_moss import environment as env
    from mikazuki.engines.kohaku_moss.extension_state import read_status
    from mikazuki.engines.kohaku_moss.manifest import UPSTREAM
    from mikazuki.engines.kohaku_moss.settings import runtime

    rt = runtime(project_root)
    commit = plan.commit or UPSTREAM.get("commit") or ""
    from mikazuki.engines.kohaku_moss.installer import installation_plan

    commands = installation_plan(rt, sources)
    for command in commands:
        log("  $ " + " ".join(command))
    if dry_run:
        log("  [dry-run] no changes")
        return 0
    ensure_uv(log)
    code = _run_install_worker(project_root, "kohaku-moss", {
        "commands": commands,
        "repair": False,
        "download_sources": sources.__dict__,
    }, log)
    status = read_status(rt)
    log(f"  status : {status.get('state')} {status.get('reason') or ''}".rstrip())
    return code


def read_engine_status(project_root: Path, engine: str) -> dict:
    """Read one engine's status without going through the async HTTP layer."""
    if engine == "kohya":
        from mikazuki.engines.kohya.extension_state import read_status
        from mikazuki.engines.kohya.settings import runtime
        return read_status(runtime())
    if engine == "ai-toolkit":
        from mikazuki.engines.ai_toolkit.extension_state import default_layout, read_extension_status
        status = read_extension_status(default_layout(project_root))
        return {"state": status.state, "reason": status.reason}
    if engine == "kohaku-moss":
        from mikazuki.engines.kohaku_moss.extension_state import read_status
        from mikazuki.engines.kohaku_moss.settings import runtime
        return read_status(runtime(project_root))
    return {"state": "unknown", "reason": f"no status reader for {engine}"}


def report_status(project_root: Path, engines: list[str], log=print) -> int:
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    os.chdir(project_root)

    worst = 0
    log("")
    log(f"{'engine':<14} {'state':<22} detail")
    for engine in engines:
        try:
            status = read_engine_status(project_root, engine)
        except Exception as exc:  # noqa: BLE001 - status is advisory here
            status = {"state": "unknown", "reason": str(exc)}
        state = str(status.get("state") or "unknown")
        detail = str(status.get("reason") or "")
        log(f"{engine:<14} {state:<22} {detail}".rstrip())
        if state not in {"ready"}:
            worst = max(worst, 1)
    return worst


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Install tier-1 training backends on a fresh clone.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  bootstrap.py --dry-run                     # show the plan for all three\n"
            "  bootstrap.py --engines kohya kohaku-moss   # install a subset\n"
            "  bootstrap.py --latest                       # resolve upstream HEAD first\n"
            "  bootstrap.py --flash-attn auto              # ask when a wheel exists\n"
        ),
    )
    parser.add_argument("--project-root", type=Path, default=None)
    parser.add_argument("--engines", nargs="+", default=list(TIER1), choices=list(TIER1))
    parser.add_argument("--latest", action="store_true", help="Resolve upstream HEAD before installing")
    parser.add_argument("--dry-run", action="store_true", help="Print the plan; change nothing")
    parser.add_argument("--status", action="store_true", help="Report state only")
    parser.add_argument("--flash-attn", choices=["auto", "yes", "no"], default="auto",
                        help="auto = ask when a wheel exists and a terminal is attached")
    parser.add_argument("--pip-index-url", default="")
    parser.add_argument("--pytorch-index-url", default="")
    parser.add_argument("--hf-endpoint", default="")
    parser.add_argument("--github-url-prefix", default="")
    args = parser.parse_args(argv)

    project_root = (args.project_root or find_project_root()).resolve()

    if args.status:
        return report_status(project_root, args.engines)

    if args.latest:
        sys.path.insert(0, str(project_root))
        import refresh_pins

        forwarded = ["--latest", "--dry-run"] if args.dry_run else ["--latest"]
        forwarded += ["--engines", *args.engines]
        return refresh_pins.main(forwarded)

    import install_flash_attn

    interactive = sys.stdin.isatty() and not args.dry_run
    failures: list[str] = []

    print(f"Project root : {project_root}")
    print(f"Engines      : {', '.join(args.engines)}")
    print(f"Lock         : {project_root / LOCK_RELATIVE}")
    print(f"Flash-attn   : {args.flash_attn}")
    if args.dry_run:
        print("[dry-run] No changes will be made.")

    for engine in args.engines:
        code = install_engine(project_root, engine, dry_run=args.dry_run, log=lambda line: print(line, flush=True))
        if code != 0:
            failures.append(engine)
            print(f"[fail] {engine} did not install (exit {code})")
            continue
        if args.dry_run:
            continue

        mode = args.flash_attn
        if mode == "no":
            continue
        payload_engine = engine
        if mode == "auto" and interactive and engine not in install_flash_attn.UNSUPPORTED_REASONS:
            probe = install_flash_attn.probe_venv(venv_python(project_root, engine))
            wheel = install_flash_attn.resolve_wheel(probe) if probe else None
            if wheel is None:
                print(f"[flash-attn] {engine}: no matching wheel -- skipping")
                continue
            answer = input(f"[flash-attn] {engine}: install {wheel.filename}? [y/N] ").strip().lower()
            if answer not in {"y", "yes"}:
                print(f"[flash-attn] {engine}: skipped by user")
                continue
        install_flash_attn.install(
            payload_engine,
            venv_python(project_root, engine),
            project_root,
            assume_yes=True,
            dry_run=False,
            log=lambda line: print(line, flush=True),
        )

    if args.dry_run:
        print("\n[dry-run] done; nothing was installed.")
        return 0

    code = report_status(project_root, args.engines)
    if failures:
        print(f"\nFailed: {', '.join(failures)}")
        return 1
    return 0 if code == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
