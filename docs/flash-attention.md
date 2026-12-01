# Flash Attention 安装指南

[中文](#中文) | [English](#english)

---

## 中文

### 概述

Flash Attention 是**可选加速**组件。三个一级后端的处理方式不同：

| 后端 | 是否需要 | 说明 |
|---|---|---|
| `kohya` | 可选 | 默认 `--attn_mode torch`（SDPA）。装上后可用 `--attn_mode flash`。sd-scripts 在 `try/except ImportError` 里导入它，缺失是受支持状态。 |
| `ai-toolkit` | 可选 | 默认 `attention_backend = native`。上游把 flash-attn 归在 `optional_packages`，装不上只警告。 |
| `kohaku-moss` | **不适用** | 依赖 `triton-windows` + `tilelang`；其固定 torch 构建的 Windows 版不带 flash attention。 |

### 安装方式

flash-attn 必须装进**对应引擎自己的 venv**（`extensions/<engine>/.venv`），
不要装进主 GUI 环境 —— 训练不在主环境里跑。

```bash
# 全量安装时顺带询问（有匹配 wheel 才问）
python scripts/cli/bootstrap.py --flash-attn auto

# 只给某个引擎装
python scripts/cli/install_flash_attn.py --engine kohya --yes
python scripts/cli/install_flash_attn.py --engine kohya --dry-run   # 只解析 wheel
python scripts/cli/install_flash_attn.py --engine kohya --status    # 看已记录状态
```

根目录的 `install_flash_attn.bat` / `.sh` 是转发到上述脚本的薄壳。

### 匹配规则

每个 flash-attn wheel 都绑定**一个精确的 torch 构建**（local version 标记形如
`+cu128torch2.7`），跨版本 import 会失败。脚本按 (CUDA, torch, Python, 平台) 精确
匹配，不做模糊降级：

| 引擎 | Python | torch | wheel 来源 |
|---|---|---|---|
| kohya | cp310 | 2.7.0+cu128 | `sdbds/flash-attention-for-windows`（`torch270+cu128`），镜像 `lldacing` |
| ai-toolkit | cp311 | 2.14.x+cu130 | `mjun0812/flash-attention-prebuild-wheels`（`v0.10.2`） |

kohya 用的 wheel 名带 `fullbackward` 后缀，表示**包含反向传播**——训练必需。
部分 Windows 构建只有前向，训练会直接失败。

**找不到匹配 wheel 时脚本只说明原因并跳过，绝不触发源码编译**：编译需要完整
MSVC 工具链，可能要数小时，为一个可选加速器让整条安装流程失败不划算。

### 首选源失败时的镜像

首选下载地址不可达时，脚本会自动尝试镜像（例如 GitHub → Hugging Face / hf-mirror）。
记录里保存实际成功的 URL。

### 状态记录

结果写入 `extensions/<engine>/install_state.json` 的 `facts.flash_attn`，包含
`state`（`installed` / `no_wheel` / `unsupported` / `failed`）、wheel 名、实际 URL
和探测到的 torch/cuda/python/平台。

**刻意不写 `install_revision`** —— 那是引擎自身依赖集的版本号，改动它会让健康引擎
被判成「需修复」。

---

## English

### Overview

Flash Attention is an **optional** accelerator. The three tier-1 backends differ:

| backend | needed | notes |
|---|---|---|
| `kohya` | optional | `--attn_mode` defaults to `torch` (SDPA). Installing enables `--attn_mode flash`. sd-scripts imports it in `try/except ImportError`; absence is supported. |
| `ai-toolkit` | optional | default `attention_backend` is `native`. Upstream lists flash-attn under `optional_packages`; a failure only warns. |
| `kohaku-moss` | **not applicable** | Uses `triton-windows` + `tilelang`; the torch build it pins ships Windows without flash attention. |

### Installing

flash-attn must go into the **engine's own venv** (`extensions/<engine>/.venv`),
never the main GUI environment — training does not run there.

```bash
python scripts/cli/bootstrap.py --flash-attn auto          # ask during a full install
python scripts/cli/install_flash_attn.py --engine kohya --yes
python scripts/cli/install_flash_attn.py --engine kohya --dry-run
python scripts/cli/install_flash_attn.py --engine kohya --status
```

`install_flash_attn.bat` / `.sh` at the repo root forward to the script above.

### Matching rules

Every flash-attn wheel binds to **one exact torch build** (local version tag such as
`+cu128torch2.7`); importing across versions fails. The script matches on
(CUDA, torch, Python, platform) exactly and never falls back to a nearby version.

kohya's wheel carries a `fullbackward` suffix, meaning the backward pass is
included — required for training. Some Windows builds are forward-only.

**When no wheel matches, the script explains why and skips. It never builds from
source**: that needs a full MSVC toolchain and can take hours, which is not a fair
trade for an optional accelerator.

### Mirrors

If the primary host is unreachable the script tries mirrors (GitHub → Hugging Face /
hf-mirror) and records the URL that actually worked.

### Recorded state

Written to `facts.flash_attn` in `extensions/<engine>/install_state.json`:
`state` (`installed` / `no_wheel` / `unsupported` / `failed`), wheel name, effective
URL, and the probed torch/cuda/python/platform. It deliberately does **not** touch
`install_revision`, which would mark a healthy engine as needing repair.
