import type { TrainingEngine } from "../training/modules"

/** Shared runtime lifecycle for optional / planned engines. */
export type EngineRuntimeState =
  | "ready"
  | "not_installed"
  | "unknown"
  | "installing"
  | "auditing"
  | "broken"
  | "disabled"
  | "coming_soon"
  | "installed_unverified"

export type EngineKind = "builtin" | "optional" | "planned"

export interface EngineDefinition {
  id: TrainingEngine
  kind: EngineKind
  /** i18n key under settings.engines.catalog.<id> */
  nameKey: string
  summaryKey: string
  /** Shown for optional engines that download large runtimes. */
  sizeHintKey?: string
  requiresGpu?: boolean
  managesRuntime: boolean
  /** Short mark for logo tile (UI). */
  mark: string
  /** Capability tags shown on cards (i18n keys under settings.engines.tags.*). */
  tags: readonly string[]
  /** Display version (UI metadata; not a live feed). */
  version: string
  /** Display last-updated date (UI metadata). */
  updatedAt: string
  recommended?: boolean
  /**
   * Support tier. Tier-1 engines are first-class: they are installed by the
   * bootstrap CLI, pinned in `config/upstream-lock.json`, and listed in the
   * training engine picker. Tier-2 engines stay installable and trainable but
   * are folded behind "more engines" so the supported surface stays small.
   */
  tier: EngineTier
}

/** `1` = first-class and pinned; `2` = still available, secondary. */
export type EngineTier = 1 | 2

/** Engines installed by `scripts/cli/bootstrap`. Mirrors `config/upstream-lock.json`. */
export const TIER1_ENGINE_IDS: readonly TrainingEngine[] = ["kohya", "ai-toolkit", "kohaku-moss"]

export function isTier1(id: TrainingEngine): boolean {
  return engineDefinition(id)?.tier === 1
}

/** Tier-1 definitions, in catalog order. */
export function tier1Engines(): readonly EngineDefinition[] {
  return ENGINE_CATALOG.filter((engine) => engine.tier === 1)
}

/** Tier-2 definitions, in catalog order. */
export function tier2Engines(): readonly EngineDefinition[] {
  return ENGINE_CATALOG.filter((engine) => engine.tier === 2)
}

/** Product cold-start / global default engine (Kohya). UI-only marker. */
export const PRODUCT_DEFAULT_ENGINE: TrainingEngine = "kohya"

export const ENGINE_CATALOG: readonly EngineDefinition[] = [
  {
    id: "kohya",
    tier: 1,
    kind: "optional",
    nameKey: "settings.engines.catalog.kohya.name",
    summaryKey: "settings.engines.catalog.kohya.summary",
    sizeHintKey: "settings.engines.catalog.kohya.sizeHint",
    requiresGpu: true,
    managesRuntime: true,
    mark: "K",
    tags: ["lora", "sd15", "sdxl", "flux", "anima", "moss-image"],
    version: "plugin",
    updatedAt: "2026-09",
  },
  {
    id: "anima-fast",
    tier: 2,
    kind: "optional",
    nameKey: "settings.engines.catalog.anima-fast.name",
    summaryKey: "settings.engines.catalog.anima-fast.summary",
    sizeHintKey: "settings.engines.catalog.anima-fast.sizeHint",
    requiresGpu: true,
    managesRuntime: true,
    mark: "AF",
    tags: ["lora", "anima", "nvidia"],
    version: "plugin",
    updatedAt: "2026-08",
    recommended: true,
  },
  {
    id: "musubi",
    tier: 2,
    kind: "optional",
    nameKey: "settings.engines.catalog.musubi.name",
    summaryKey: "settings.engines.catalog.musubi.summary",
    sizeHintKey: "settings.engines.catalog.musubi.sizeHint",
    requiresGpu: true,
    managesRuntime: true,
    mark: "M",
    tags: ["lora", "krea2", "ideogram4", "nvidia"],
    version: "plugin",
    updatedAt: "2026-08",
  },
  {
    id: "ai-toolkit",
    tier: 1,
    kind: "optional",
    nameKey: "settings.engines.catalog.ai-toolkit.name",
    summaryKey: "settings.engines.catalog.ai-toolkit.summary",
    sizeHintKey: "settings.engines.catalog.ai-toolkit.sizeHint",
    requiresGpu: true,
    managesRuntime: true,
    mark: "AT",
    tags: ["lora", "sdxl", "flux", "klein", "krea2", "anima", "qwen-image-21", "nvidia"],
    version: "plugin",
    updatedAt: "2026-08",
  },
  {
    id: "diffsynth",
    tier: 2, kind: "optional", nameKey: "settings.engines.catalog.diffsynth.name",
    summaryKey: "settings.engines.catalog.diffsynth.summary", sizeHintKey: "settings.engines.catalog.diffsynth.sizeHint",
    requiresGpu: true, managesRuntime: true, mark: "DS", tags: ["lora", "qwen-image-21", "nvidia"],
    version: "plugin", updatedAt: "2026-09",
  },
  {
    id: "moss",
    tier: 2, kind: "optional", nameKey: "settings.engines.catalog.moss.name",
    summaryKey: "settings.engines.catalog.moss.summary", sizeHintKey: "settings.engines.catalog.moss.sizeHint",
    requiresGpu: true, managesRuntime: true, mark: "MO", tags: ["lora", "moss-image", "nvidia"],
    version: "alpha", updatedAt: "2026-10",
  },
  {
    id: "kohaku-moss",
    tier: 1, kind: "optional", nameKey: "settings.engines.catalog.kohaku-moss.name",
    summaryKey: "settings.engines.catalog.kohaku-moss.summary",
    sizeHintKey: "settings.engines.catalog.kohaku-moss.sizeHint",
    requiresGpu: true, managesRuntime: true, mark: "KM",
    tags: ["lora", "moss-image", "nvidia", "experimental", "high-performance"],
    version: "experimental", updatedAt: "2026-10",
  },
] as const

export function engineDefinition(id: TrainingEngine): EngineDefinition | undefined {
  return ENGINE_CATALOG.find((engine) => engine.id === id)
}
