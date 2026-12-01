"""Pinned KohakuMossTrainer engine registration."""

from mikazuki.engines.upstream_pin import pinned

ENGINE_ID = "kohaku-moss"
KIND = "plugin"
TRAIN_TYPES = {"kohaku-moss-image-lora": "moss-image"}
UPSTREAM = {
    "repo": "KohakuBlueleaf/KohakuMossTrainer",
    "branch": "main",
    # config/upstream-lock.json is authoritative; this is only the fallback.
    "commit": pinned("kohaku-moss", "78416a26f947ea075feb1c4d48db5f069d515c02"),
    "github": "https://github.com/KohakuBlueleaf/KohakuMossTrainer.git",
    "zip": None,
    "gitee": None,
}
FEATURE_FLAG_ENV = "LORA_ENABLE_KOHAKU_MOSS"
CAPABILITIES = {
    "model_families": ["moss-image"],
    "tasks": ["lora"],
    "variants": ["moss-image"],
}
PATCHES = ["windows-triton-called-process-fallback-v1"]
REQUIRES = {"python": "3.12", "accelerator": "cuda"}
SLIM_SUPPORTED = False
