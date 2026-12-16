import type { EditorTool, Position, Scenario, TerrainType } from "./types";

export function samePosition(a: Position, b: Position): boolean {
  return a.row === b.row && a.col === b.col;
}

function removePosition(list: Position[], position: Position): Position[] {
  return list.filter((item) => !samePosition(item, position));
}

function setScenarioTerrain(
  scenario: Scenario,
  position: Position,
  type: TerrainType
): Scenario {
  const existingTerrain = scenario.terrain ?? [];

  return {
    ...scenario,
    terrain: [
      ...existingTerrain.filter(
        (cell) => !samePosition(cell.position, position)
      ),
      {
        position,
        type,
      },
    ],
  };
}

function clearScenarioTerrain(scenario: Scenario, position: Position): Scenario {
  return {
    ...scenario,
    terrain: (scenario.terrain ?? []).filter(
      (cell) => !samePosition(cell.position, position)
    ),
  };
}

/**
 * Applies one editor tool to one cell. Returns null when the edit is not
 * allowed (for example, placing an obstacle on the start cell).
 */
export function applyEditorTool(
  scenario: Scenario,
  tool: EditorTool,
  position: Position
): Scenario | null {
  if (tool === "start") {
    if (samePosition(position, scenario.goal)) {
      return null;
    }

    return clearScenarioTerrain(
      {
        ...scenario,
        start: position,
        obstacles: removePosition(scenario.obstacles, position),
      },
      position
    );
  }

  if (tool === "goal") {
    if (samePosition(position, scenario.start)) {
      return null;
    }

    return clearScenarioTerrain(
      {
        ...scenario,
        goal: position,
        obstacles: removePosition(scenario.obstacles, position),
      },
      position
    );
  }

  if (tool === "obstacle") {
    if (
      samePosition(position, scenario.start) ||
      samePosition(position, scenario.goal)
    ) {
      return null;
    }

    const alreadyObstacle = scenario.obstacles.some((obstacle) =>
      samePosition(obstacle, position)
    );

    return clearScenarioTerrain(
      {
        ...scenario,
        obstacles: alreadyObstacle
          ? removePosition(scenario.obstacles, position)
          : [...scenario.obstacles, position],
      },
      position
    );
  }

  if (tool === "rough" || tool === "slow") {
    if (
      samePosition(position, scenario.start) ||
      samePosition(position, scenario.goal) ||
      scenario.obstacles.some((obstacle) => samePosition(obstacle, position))
    ) {
      return null;
    }

    const existingTerrain = scenario.terrain?.find((cell) =>
      samePosition(cell.position, position)
    );

    return existingTerrain?.type === tool
      ? clearScenarioTerrain(scenario, position)
      : setScenarioTerrain(scenario, position, tool);
  }

  return clearScenarioTerrain(
    {
      ...scenario,
      obstacles: removePosition(scenario.obstacles, position),
    },
    position
  );
}
