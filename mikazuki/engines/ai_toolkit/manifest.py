"""AI Toolkit (ostris/ai-toolkit) engine pack manifest (contract: mikazuki.engines.manifest)."""

ENGINE_ID = "ai-toolkit"
KIND = "plugin"

from .capabilities import MODELS, TRAIN_TYPES
from mikazuki.engines.upstream_pin import pinned

UPSTREAM = {
    "repo": "ostris/ai-toolkit",
    # Includes Qwen Image 2.1 and the local-first component loaders.
    # config/upstream-lock.json is authoritative; this is only the fallback.
    "commit": pinned("ai-toolkit", "bb62fea3d33287147aee9c8b7b4886b0ba465a52"),
    "zip": None,
    "github": "https://github.com/ostris/ai-toolkit.git",
    "gitee": None,
}

FEATURE_FLAG_ENV = "LORA_ENABLE_AI_TOOLKIT"

CAPABILITIES = {
    "model_families": ["sdxl", "sd15", "flux", "flux2-klein", "krea2", "anima", "qwen-image-21", "ideogram4"],
    "tasks": ["lora"],
    "variants": list(MODELS),
    "models": MODELS,
}

PATCHES = []

REQUIRES = {}
SLIM_SUPPORTED = False
