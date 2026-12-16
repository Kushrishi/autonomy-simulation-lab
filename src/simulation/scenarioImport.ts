import type { Position, Scenario, TerrainCell, TerrainType } from "./types";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function samePosition(a: Position, b: Position): boolean {
  return a.row === b.row && a.col === b.col;
}

function isValidGridSize(rows: unknown, cols: unknown): boolean {
  return (
    typeof rows === "number" &&
    typeof cols === "number" &&
    Number.isInteger(rows) &&
    Number.isInteger(cols) &&
    rows > 1 &&
    cols > 1 &&
    rows <= 50 &&
    cols <= 50
  );
}

function isValidPositionValue(
  value: unknown,
  rows: number,
  cols: number
): value is Position {
  if (!isRecord(value)) {
    return false;
  }

  const { row, col } = value;

  return (
    typeof row === "number" &&
    typeof col === "number" &&
    Number.isInteger(row) &&
    Number.isInteger(col) &&
    row >= 0 &&
    row < rows &&
    col >= 0 &&
    col < cols
  );
}

function isTerrainTypeValue(value: unknown): value is TerrainType {
  return value === "normal" || value === "rough" || value === "slow";
}

type FieldResult<T> = { value: T } | { error: string };

function parsePositions(
  value: unknown,
  rows: number,
  cols: number
): FieldResult<Position[]> {
  if (!Array.isArray(value)) {
    return { error: '"obstacles" must be a list of {"row", "col"} cells.' };
  }

  const positions: Position[] = [];

  for (const [index, item] of value.entries()) {
    if (!isValidPositionValue(item, rows, cols)) {
      return {
        error: `"obstacles[${index}]" must be a {"row", "col"} cell inside the ${rows} x ${cols} grid.`,
      };
    }

    positions.push({
      row: item.row,
      col: item.col,
    });
  }

  return { value: positions };
}

function parseTerrain(
  value: unknown,
  rows: number,
  cols: number
): FieldResult<TerrainCell[]> {
  if (value === undefined) {
    return { value: [] };
  }

  if (!Array.isArray(value)) {
    return { error: '"terrain" must be a list of {"position", "type"} entries.' };
  }

  const terrain: TerrainCell[] = [];

  for (const [index, item] of value.entries()) {
    if (!isRecord(item)) {
      return { error: `"terrain[${index}]" must be an object with "position" and "type".` };
    }

    if (!isValidPositionValue(item.position, rows, cols)) {
      return {
        error: `"terrain[${index}].position" must be a {"row", "col"} cell inside the ${rows} x ${cols} grid.`,
      };
    }

    if (!isTerrainTypeValue(item.type)) {
      return {
        error: `"terrain[${index}].type" must be "normal", "rough" or "slow".`,
      };
    }

    if (item.type !== "normal") {
      terrain.push({
        position: {
          row: item.position.row,
          col: item.position.col,
        },
        type: item.type,
      });
    }
  }

  return { value: terrain };
}

export type ScenarioValidation =
  | { scenario: Scenario; error?: undefined }
  | { scenario?: undefined; error: string };

/**
 * Validates an imported scenario and, when it is invalid, names the first
 * field that failed so the user can fix the file.
 */
export function validateImportedScenario(value: unknown): ScenarioValidation {
  if (!isRecord(value) || Array.isArray(value)) {
    return { error: "The file must contain one JSON object describing a scenario." };
  }

  const { name, rows, cols, start, goal, obstacles, terrain } = value;

  if (typeof name !== "string") {
    return { error: '"name" must be a string.' };
  }

  if (!isValidGridSize(rows, cols)) {
    return { error: '"rows" and "cols" must be whole numbers from 2 to 50.' };
  }

  const parsedRows = Number(rows);
  const parsedCols = Number(cols);

  if (!isValidPositionValue(start, parsedRows, parsedCols)) {
    return {
      error: `"start" must be a {"row", "col"} cell inside the ${parsedRows} x ${parsedCols} grid.`,
    };
  }

  if (!isValidPositionValue(goal, parsedRows, parsedCols)) {
    return {
      error: `"goal" must be a {"row", "col"} cell inside the ${parsedRows} x ${parsedCols} grid.`,
    };
  }

  const parsedObstacles = parsePositions(obstacles, parsedRows, parsedCols);
  if ("error" in parsedObstacles) {
    return { error: parsedObstacles.error };
  }

  const parsedTerrain = parseTerrain(terrain, parsedRows, parsedCols);
  if ("error" in parsedTerrain) {
    return { error: parsedTerrain.error };
  }

  return {
    scenario: {
      name: name.trim() || "Imported Scenario",
      rows: parsedRows,
      cols: parsedCols,
      start: {
        row: start.row,
        col: start.col,
      },
      goal: {
        row: goal.row,
        col: goal.col,
      },
      obstacles: parsedObstacles.value.filter(
        (obstacle) =>
          !samePosition(obstacle, start) && !samePosition(obstacle, goal)
      ),
      terrain: parsedTerrain.value.filter(
        (cell) =>
          !samePosition(cell.position, start) &&
          !samePosition(cell.position, goal) &&
          !parsedObstacles.value.some((obstacle) =>
            samePosition(obstacle, cell.position)
          )
      ),
    },
  };
}

export function parseImportedScenario(value: unknown): Scenario | null {
  return validateImportedScenario(value).scenario ?? null;
}
