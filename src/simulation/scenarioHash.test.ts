import { describe, expect, it } from "vitest";
import { decodeHash, encodeHash } from "./scenarioHash";
import { applyEditorTool } from "./scenarioEdit";
import { validateImportedScenario } from "./scenarioImport";
import { scenarios } from "./scenarios";

describe("scenario URL hash", () => {
  it("references a built-in scenario by name", () => {
    const hash = encodeHash(scenarios[1], "A*", true, scenarios);
    expect(hash).toContain("scenario=");
    expect(decodeHash(hash, scenarios)).toEqual({
      scenario: scenarios[1],
      planner: "A*",
      dynamic: true,
    });
  });

  it("embeds an edited scenario and restores it exactly", () => {
    const edited = applyEditorTool(scenarios[0], "obstacle", { row: 0, col: 5 });
    expect(edited).not.toBeNull();
    const hash = encodeHash(edited!, "Dijkstra", false, scenarios);
    expect(hash).toContain("grid=");
    const decoded = decodeHash(hash, scenarios);
    expect(decoded.scenario).toEqual(edited);
    expect(decoded.planner).toBe("Dijkstra");
  });

  it("ignores malformed or unknown values", () => {
    expect(decodeHash("#grid=%%%&planner=Nope", scenarios)).toEqual({});
    expect(decodeHash("#scenario=Missing", scenarios).scenario).toBeUndefined();
  });
});

describe("editor tools", () => {
  it("refuses an obstacle on the start cell", () => {
    expect(applyEditorTool(scenarios[0], "obstacle", scenarios[0].start)).toBeNull();
  });
});

describe("import error messages", () => {
  const base = { name: "x", rows: 4, cols: 4, start: { row: 0, col: 0 }, goal: { row: 3, col: 3 }, obstacles: [] };

  it.each([
    [{ ...base, goal: { row: 9, col: 0 } }, '"goal"'],
    [{ ...base, rows: 1 }, '"rows" and "cols"'],
    [{ ...base, obstacles: [{ row: 0, col: 1 }, { row: 7, col: 7 }] }, '"obstacles[1]"'],
    [{ ...base, terrain: [{ position: { row: 1, col: 1 }, type: "mud" }] }, '"terrain[0].type"'],
    [[], "JSON object"],
  ])("names the failing field", (input, field) => {
    expect(validateImportedScenario(input).error).toContain(field);
  });
});
