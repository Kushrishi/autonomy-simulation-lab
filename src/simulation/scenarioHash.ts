import { validateImportedScenario } from "./scenarioImport";
import type { PlannerName, Scenario } from "./types";

const plannerNames: PlannerName[] = ["BFS", "A*", "Dijkstra"];

export type HashState = {
  scenario?: Scenario;
  planner?: PlannerName;
  dynamic?: boolean;
};

function toBase64Url(text: string): string {
  const bytes = new TextEncoder().encode(text);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromBase64Url(text: string): string {
  const padded = text.replace(/-/g, "+").replace(/_/g, "/");
  const binary = atob(padded + "=".repeat((4 - (padded.length % 4)) % 4));
  const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

function sameScenario(a: Scenario, b: Scenario): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

/**
 * Writes the scenario, planner and dynamic mode into a URL hash. Built-in
 * scenarios are referenced by name; edited or imported ones are embedded.
 */
export function encodeHash(
  scenario: Scenario,
  planner: PlannerName,
  dynamic: boolean,
  builtIns: Scenario[]
): string {
  const params = new URLSearchParams();
  const builtIn = builtIns.find((item) => item.name === scenario.name);

  if (builtIn && sameScenario(builtIn, scenario)) {
    params.set("scenario", scenario.name);
  } else {
    params.set("grid", toBase64Url(JSON.stringify(scenario)));
  }

  params.set("planner", planner);
  if (dynamic) params.set("dynamic", "1");

  return `#${params.toString()}`;
}

export function decodeHash(hash: string, builtIns: Scenario[]): HashState {
  const params = new URLSearchParams(hash.replace(/^#/, ""));
  const state: HashState = {};

  const scenarioName = params.get("scenario");
  const grid = params.get("grid");

  if (scenarioName) {
    state.scenario = builtIns.find((item) => item.name === scenarioName);
  } else if (grid) {
    try {
      state.scenario = validateImportedScenario(JSON.parse(fromBase64Url(grid))).scenario;
    } catch {
      state.scenario = undefined;
    }
  }

  const planner = params.get("planner");
  if (planner && (plannerNames as string[]).includes(planner)) {
    state.planner = planner as PlannerName;
  }

  if (params.has("dynamic")) {
    state.dynamic = params.get("dynamic") === "1";
  }

  return state;
}
