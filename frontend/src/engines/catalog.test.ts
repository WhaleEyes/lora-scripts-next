import { describe, expect, it } from "vitest"
import { ENGINE_CATALOG, TIER1_ENGINE_IDS, engineDefinition, isTier1, tier1Engines, tier2Engines } from "./catalog"

describe("engine catalog", () => {
  it("keeps kohya and anima-fast optional managed engines", () => {
    expect(engineDefinition("kohya")?.kind).toBe("optional")
    expect(engineDefinition("kohya")?.managesRuntime).toBe(true)
    expect(engineDefinition("anima-fast")?.kind).toBe("optional")
    expect(engineDefinition("anima-fast")?.managesRuntime).toBe(true)
    expect(ENGINE_CATALOG.some((engine) => engine.id === "musubi" && engine.kind === "optional" && engine.managesRuntime)).toBe(true)
  })

  it("marks exactly the three installed backends as tier 1", () => {
    expect(tier1Engines().map((engine) => engine.id).sort()).toEqual([...TIER1_ENGINE_IDS].sort())
    expect(isTier1("kohya")).toBe(true)
    expect(isTier1("ai-toolkit")).toBe(true)
    expect(isTier1("kohaku-moss")).toBe(true)
  })

  it("keeps the secondary engines present but tier 2", () => {
    for (const id of ["anima-fast", "musubi", "diffsynth", "moss"] as const) {
      expect(engineDefinition(id)?.tier).toBe(2)
      expect(isTier1(id)).toBe(false)
    }
    expect(tier2Engines().map((engine) => engine.id).sort()).toEqual(["anima-fast", "diffsynth", "moss", "musubi"])
  })

  it("gives every engine a tier so nothing is silently unsupported", () => {
    expect(ENGINE_CATALOG.every((engine) => engine.tier === 1 || engine.tier === 2)).toBe(true)
  })
})
