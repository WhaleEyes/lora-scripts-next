#!/usr/bin/env python3
"""Install flash-attn into a specific engine venv, when a matching wheel exists.

flash-attn is **optional** for every backend in this fork:

* ``kohya``       -- ``--attn_mode`` defaults to ``torch`` (SDPA); sd-scripts
                    imports flash-attn inside ``try/except ImportError``. Installing
                    it makes ``--attn_mode flash`` available.
* ``ai-toolkit``  -- default ``attention_backend`` is ``native``; upstream lists
                    flash-attn under ``optional_packages`` ("accelerators the
                    training code can live without").
* ``kohaku-moss`` -- not a dependency at all; its Windows path is
                    ``triton-windows`` + ``tilelang`` and the torch build it uses
                    ships without flash attention.

Every flash-attn wheel binds to one exact torch build (the local version tag is
``+cuXXXtorchY.YY``), so this module resolves an exact (cuda, torch, python,
platform) match and never falls back to compiling. A build from source needs a
full MSVC toolchain and up to two hours; failing loudly there would break a
bootstrap for an optional accelerator. Missing wheel => explain and skip.

The result is recorded in ``extensions/<engine>/install_state.json`` under
``facts.flash_attn``. That field is deliberately *not* ``install_revision``:
bumping it would flip a healthy engine to ``installed_unverified``.
"""
from __future__ import annotations

import json
import shutil
import platform
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# mjun0812 publishes Windows and Linux wheels for torch builds upstream omits;
# ai-toolkit's own install manager sources its wheels from the same project.
MJUN_RELEASE_BASE = "https://github.com/mjun0812/flash-attention-prebuild-wheels/releases/download"
# sdbds builds Windows wheels for the torch version kohya pins. The "fullbackward"
# marker matters: training needs the backward pass, and some Windows builds in the
# wild ship forward-only for speed.
SDBDS_RELEASE_BASE = "https://github.com/sdbds/flash-attention-for-windows/releases/download"
# lldacing mirrors the same torch 2.7 / cu128 Windows build on Hugging Face, which
# works in mainland China via hf-mirror.com. This is the source the repo's original
# install_flash_attn.bat pointed at.
LLDACING_HF_BASE = "https://huggingface.co/lldacing/flash-attention-windows-wheel/resolve/main"
LLDACING_MIRROR_BASE = "https://hf-mirror.com/lldacing/flash-attention-windows-wheel/resolve/main"

# (cuda, torch_major_minor, python_tag, platform_tag) -> (release_tag, wheel filename, source)
KNOWN_WHEELS: dict[tuple[str, str, str, str], tuple[str, str, str]] = {
    # --- torch 2.14 (cu126 / cu130 / cu132), one wheel per cp3XX, win_amd64 ---
    **{
        (cuda, "2.14", f"cp3{n}", "win_amd64"): (
            "v0.10.2", f"flash_attn-2.8.3+{cuda}torch2.14-cp3{n}-cp3{n}-win_amd64.whl", "mjun",
        )
        for cuda in ("cu126", "cu130", "cu132")
        for n in range(10, 15)
    },
    # --- torch 2.13 (cu126 / cu130 / cu132) ---
    **{
        (cuda, "2.13", f"cp3{n}", "win_amd64"): (
            "v0.9.52", f"flash_attn-2.8.3+{cuda}torch2.13-cp3{n}-cp3{n}-win_amd64.whl", "mjun",
        )
        for cuda in ("cu126", "cu130", "cu132")
        for n in range(10, 15)
    },
    # --- torch 2.7 / cu128: the kohya pin. mjun0812 only builds torch 2.7 for
    # cp313 Linux, so these come from sdbds (and its HF mirror). ---
    ("cu128", "2.7", "cp310", "win_amd64"): (
        "torch270+cu128",
        "flash_attn-2.7.4.post1+cu128torch2.7.0cxx11abiFALSEfullbackward-cp310-cp310-win_amd64.whl",
        "sdbds",
    ),
    ("cu128", "2.7", "cp311", "win_amd64"): (
        "torch270+cu128",
        "flash_attn-2.7.4.post1+cu128torch2.7.0cxx11abiFALSEfullbackward-cp311-cp311-win_amd64.whl",
        "sdbds",
    ),
    # --- Linux: upstream Dao-AILab publishes cu12 wheels for torch 2.6 ---
    ("cu12", "2.6", "cp310", "linux_x86_64"): (
        "v2.8.3.post2", "flash_attn-2.8.3.post2+cu12torch2.6cxx11abiFALSE-cp310-cp310-linux_x86_64.whl", "upstream",
    ),
}


def wheel_url(release_tag: str, filename: str, source: str) -> str:
    if source == "sdbds":
        return f"{SDBDS_RELEASE_BASE}/{release_tag.replace('+', '%2B')}/{filename}"
    if source == "upstream":
        return f"https://github.com/Dao-AILab/flash-attention/releases/download/{release_tag}/{filename}"
    return f"{MJUN_RELEASE_BASE}/{release_tag}/{filename}"


def mirror_candidates(url: str) -> list[str]:
    """Alternate URLs to try when the primary host is unreachable."""
    if LLDACING_HF_BASE in url:
        return [url.replace(LLDACING_HF_BASE, LLDACING_MIRROR_BASE)]
    if url.startswith(SDBDS_RELEASE_BASE):
        # The same build is mirrored on Hugging Face; swap the "fullbackward"
        # suffix off, since the mirror uses the plain wheel name.
        name = url.rsplit("/", 1)[-1].replace("fullbackward", "")
        return [f"{LLDACING_HF_BASE}/{name}", f"{LLDACING_MIRROR_BASE}/{name}"]
    return []

# Engines that do not consume flash-attn, with the reason shown to the user.
UNSUPPORTED_REASONS: dict[str, str] = {
    "kohaku-moss": (
        "KohakuMossTrainer does not use flash-attn: its Windows path is triton-windows + "
        "tilelang, and the torch build it pins ships without flash attention."
    ),
}


@dataclass(frozen=True)
class WheelMatch:
    url: str
    filename: str
    cuda: str
    torch: str
    python_tag: str
    platform_tag: str
    alternates: tuple[str, ...] = ()


@dataclass(frozen=True)
class Probe:
    """What an engine venv actually has installed."""

    python_tag: str
    torch: str
    cuda: str
    platform_tag: str


def platform_tag() -> str:
    if sys.platform == "win32":
        return "win_amd64"
    machine = platform.machine().lower()
    if machine in {"aarch64", "arm64"}:
        return "linux_aarch64"
    return "linux_x86_64"


def python_tag(version: str | None = None) -> str:
    """``3.12`` -> ``cp312``."""
    if not version:
        major, minor = sys.version_info[:2]
        return f"cp{major}{minor}"
    parts = version.split(".")
    return f"cp{parts[0]}{parts[1]}"


def probe_venv(venv_python: Path) -> Probe | None:
    """Read the torch build and interpreter tag out of an engine venv."""
    if not venv_python.is_file():
        return None
    script = (
        "import json,platform,sys\n"
        "try:\n"
        "    import torch\n"
        "    v=torch.__version__\n"
        "    cuda=torch.version.cuda or ''\n"
        "except Exception:\n"
        "    v=''; cuda=''\n"
        "print(json.dumps({'torch':v,'cuda':cuda,'tag':'cp%d%d'%sys.version_info[:2]}))\n"
    )
    try:
        result = subprocess.run(
            [str(venv_python), "-c", script],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    try:
        data = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None
    torch_version = str(data.get("torch") or "")
    if not torch_version:
        return None
    # "2.7.0+cu128" -> torch "2.7", cuda "cu128"
    core = torch_version.split("+", 1)[0]
    local = torch_version.split("+", 1)[1] if "+" in torch_version else ""
    torch_short = ".".join(core.split(".")[:2])
    cuda = str(data.get("cuda") or "")
    cuda_short = "cu" + cuda.replace(".", "") if cuda else ""
    if not cuda_short and local.startswith("cu"):
        cuda_short = local.split("torch")[0]
    return Probe(python_tag=str(data.get("tag") or python_tag()), torch=torch_short,
                 cuda=cuda_short, platform_tag=platform_tag())


def resolve_wheel(probe: Probe) -> WheelMatch | None:
    """Exact match only; never guess across torch or CUDA boundaries."""
    key_variants = [(probe.cuda, probe.torch, probe.python_tag, probe.platform_tag)]
    # Upstream Linux wheels are tagged cu12 (generic 12.x), not cu124/cu128.
    if probe.platform_tag.startswith("linux") and probe.cuda.startswith("cu12"):
        key_variants.append(("cu12", probe.torch, probe.python_tag, probe.platform_tag))
    for key in key_variants:
        hit = KNOWN_WHEELS.get(key)
        if hit:
            tag, filename, source = hit
            return WheelMatch(
                url=wheel_url(tag, filename, source),
                filename=filename,
                cuda=probe.cuda,
                torch=probe.torch,
                python_tag=probe.python_tag,
                platform_tag=probe.platform_tag,
                alternates=tuple(mirror_candidates(wheel_url(tag, filename, source))),
            )
    return None


def explain_missing(probe: Probe) -> str:
    supported = sorted({f"{c}/{t}/{p}/{pl}" for (c, t, p, pl) in KNOWN_WHEELS})
    return (
        f"No flash-attn wheel for cuda={probe.cuda or '?'} torch={probe.torch} "
        f"python={probe.python_tag} platform={probe.platform_tag}. "
        "Building from source needs a full MSVC toolchain and can take hours, so this is skipped. "
        f"Known combinations: {', '.join(supported)}"
    )


# engine id -> on-disk directory under extensions/. They differ: the extension
# directory for "ai-toolkit" is "ai_toolkit", while kohaku-moss keeps its hyphen.
EXTENSION_DIR: dict[str, str] = {
    "kohya": "kohya",
    "ai-toolkit": "ai_toolkit",
    "kohaku-moss": "kohaku-moss",
}


def state_file_for(engine: str, project_root: Path) -> Path:
    return project_root / "extensions" / EXTENSION_DIR.get(engine, engine) / "install_state.json"


def record_state(engine: str, project_root: Path, payload: dict) -> None:
    """Merge ``facts.flash_attn`` into the engine's install state.

    ``install_revision`` is intentionally left untouched: changing it would make
    ``read_status`` report a healthy engine as ``installed_unverified``.
    """
    path = state_file_for(engine, project_root)
    if not path.is_file():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    facts = data.setdefault("facts", {})
    if not isinstance(facts, dict):
        facts = data["facts"] = {}
    facts["flash_attn"] = payload
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def read_state(engine: str, project_root: Path) -> dict | None:
    path = state_file_for(engine, project_root)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    facts = data.get("facts") if isinstance(data, dict) else None
    if isinstance(facts, dict):
        recorded = facts.get("flash_attn")
        if isinstance(recorded, dict):
            return recorded
    return None


def install(
    engine: str,
    venv_python: Path,
    project_root: Path,
    *,
    assume_yes: bool = False,
    dry_run: bool = False,
    log=print,
) -> dict:
    """Resolve, optionally install, and record. Never raises for a missing wheel."""
    reason = UNSUPPORTED_REASONS.get(engine)
    if reason:
        log(f"[flash-attn] {engine}: skipped -- {reason}")
        payload = {"state": "unsupported", "reason": reason}
        if not dry_run:
            record_state(engine, project_root, payload)
        return payload

    existing = read_state(engine, project_root)
    if existing and existing.get("state") == "installed":
        log(f"[flash-attn] {engine}: already installed ({existing.get('wheel', '?')})")
        return existing

    probe = probe_venv(venv_python)
    if probe is None:
        reason = f"cannot read the torch build from {venv_python}"
        log(f"[flash-attn] {engine}: skipped -- {reason}")
        return {"state": "unknown", "reason": reason}

    wheel = resolve_wheel(probe)
    if wheel is None:
        reason = explain_missing(probe)
        log(f"[flash-attn] {engine}: skipped -- {reason}")
        payload = {"state": "no_wheel", "reason": reason, "torch": probe.torch,
                   "cuda": probe.cuda, "python": probe.python_tag, "platform": probe.platform_tag}
        if not dry_run:
            record_state(engine, project_root, payload)
        return payload

    log(f"[flash-attn] {engine}: wheel {wheel.filename}")
    if not assume_yes:
        log(f"[flash-attn] {engine}: pass --flash-attn yes (or confirm interactively) to install")
    if dry_run:
        return {"state": "planned", "wheel": wheel.filename, "url": wheel.url}

    # Engine venvs are created by uv and carry no pip; install through uv, which
    # is also what every other engine installer in this repo uses.
    uv = shutil.which("uv") or "uv"
    urls = [wheel.url, *wheel.alternates]
    last_reason = ""
    installed_from = ""
    for index, url in enumerate(urls):
        command = [uv, "pip", "install", "--python", str(venv_python), "--no-deps", url]
        log("[flash-attn] $ " + " ".join(command))
        try:
            result = subprocess.run(command, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace", timeout=1800)
        except (OSError, subprocess.SubprocessError) as exc:
            last_reason = str(exc)
            log(f"[flash-attn] {engine}: {last_reason}")
            continue
        if result.returncode == 0:
            installed_from = url
            break
        tail = (result.stderr or result.stdout or "").strip().splitlines()[-3:]
        last_reason = " | ".join(tail)
        log(f"[flash-attn] {engine}: source {index + 1}/{len(urls)} failed ({last_reason})")
        if index + 1 < len(urls):
            log("[flash-attn] trying the next mirror ...")

    if not installed_from:
        payload = {"state": "failed", "reason": last_reason, "wheel": wheel.filename,
                   "sources_tried": urls}
        record_state(engine, project_root, payload)
        return payload

    payload = {
        "state": "installed",
        "wheel": wheel.filename,
        "url": installed_from,
        "torch": probe.torch,
        "cuda": probe.cuda,
        "python": probe.python_tag,
        "platform": probe.platform_tag,
    }
    record_state(engine, project_root, payload)
    log(f"[flash-attn] {engine}: installed")
    return payload


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Install flash-attn into an engine venv when a wheel exists.")
    parser.add_argument("--engine", required=True, help="kohya / ai-toolkit / kohaku-moss")
    parser.add_argument("--project-root", type=Path, default=None)
    parser.add_argument("--yes", action="store_true", help="Do not ask for confirmation")
    parser.add_argument("--dry-run", action="store_true", help="Resolve the wheel and stop")
    parser.add_argument("--status", action="store_true", help="Print the recorded state and exit")
    args = parser.parse_args(argv)

    root = (args.project_root or Path(__file__).resolve().parents[2]).resolve()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    if args.status:
        print(json.dumps(read_state(args.engine, root), ensure_ascii=False, indent=2))
        return 0

    from mikazuki.engines.registry import get_pack

    pack = get_pack(args.engine)
    if pack is None:
        print(f"Unknown engine: {args.engine}", file=sys.stderr)
        return 2

    venv_python = root / "extensions" / args.engine.replace("-", "_") / ".venv" / (
        "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
    )
    payload = install(args.engine, venv_python, root, assume_yes=args.yes,
                      dry_run=args.dry_run, log=lambda line: print(line, flush=True))
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if payload.get("state") in {"installed", "unsupported", "no_wheel", "planned", "unknown"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
