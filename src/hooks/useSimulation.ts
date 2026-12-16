import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { runAstar } from "../planning/astar";
import { runBfs } from "../planning/bfs";
import { runDijkstra } from "../planning/dijkstra";
import {
  buildScenarioWithDynamicObstacle,
  chooseDynamicObstaclePosition,
  createReplanningScenario,
  positionListIncludes,
} from "../simulation/dynamicObstacles";
import { buildLocalizationSamples } from "../localization/localization";
import type {
  LocalizationSample,
  PlannerName,
  PlannerResult,
  Position,
  Scenario,
  SimulationMetrics,
} from "../simulation/types";

const SEARCH_INTERVAL_MS = 18;
const RUN_INTERVAL_MS = 180;
const LOCALIZATION_NOISE = 0.35;

export const playbackSpeeds = [0.5, 1, 2, 4] as const;
export type PlaybackSpeed = (typeof playbackSpeeds)[number];

const emptyResult: PlannerResult = {
  path: [],
  visited: [],
  success: false,
  pathCost: 0,
};

// Runs the selected path planner and measures its runtime.
export function runPlannerForScenario(
  planner: PlannerName,
  scenario: Scenario
): { result: PlannerResult; runtimeMs: number } {
  const startTime = performance.now();

  const result =
    planner === "BFS"
      ? runBfs(scenario)
      : planner === "A*"
        ? runAstar(scenario)
        : runDijkstra(scenario);

  return { result, runtimeMs: performance.now() - startTime };
}

// Mutable state of one robot run, kept in a ref so that the timer, pause,
// resume and step controls all advance the same run.
type RunState = {
  planner: PlannerName;
  dynamicMode: boolean;
  activePath: Position[];
  activeVisited: Position[];
  runtimeMs: number;
  runtimeScenario: Scenario;
  obstacleInserted: boolean;
  // Index of the next path position to show.
  step: number;
  // Highest path index shown so far in the current segment.
  maxShown: number;
  finished: boolean;
};

type UseSimulationOptions = {
  scenario: Scenario;
  planner: PlannerName;
  dynamicMode: boolean;
};

export function useSimulation({ scenario, planner, dynamicMode }: UseSimulationOptions) {
  const timerRef = useRef<number | null>(null);
  const runRef = useRef<RunState | null>(null);

  const [speed, setSpeed] = useState<PlaybackSpeed>(1);
  const speedRef = useRef<PlaybackSpeed>(1);

  const [plannedAlgorithm, setPlannedAlgorithm] = useState<PlannerName | null>(null);
  const [robotPosition, setRobotPosition] = useState<Position>(scenario.start);
  const [plannerResult, setPlannerResult] = useState<PlannerResult>(emptyResult);
  const [visibleVisited, setVisibleVisited] = useState<Position[]>([]);
  const [visiblePath, setVisiblePath] = useState<Position[]>([]);
  const [isAnimating, setIsAnimating] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [replayMax, setReplayMax] = useState(-1);
  // Mirrors runRef for rendering: no run, a run in progress, or a finished run.
  const [runPhase, setRunPhase] = useState<"none" | "active" | "finished">("none");
  const [dynamicObstaclePosition, setDynamicObstaclePosition] =
    useState<Position | null>(null);
  const [replanCount, setReplanCount] = useState(0);
  const [metrics, setMetrics] = useState<SimulationMetrics>({
    algorithm: planner,
    pathLength: 0,
    nodesVisited: 0,
    currentStep: 0,
    runtimeMs: 0,
    status: "idle",
  });
  const [localizationSamples, setLocalizationSamples] = useState<LocalizationSample[]>([]);
  const [localizationStep, setLocalizationStep] = useState(0);

  const stopTimer = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  useEffect(() => stopTimer, [stopTimer]);

  const displayedScenario = useMemo(
    () => buildScenarioWithDynamicObstacle(scenario, dynamicObstaclePosition),
    [scenario, dynamicObstaclePosition]
  );

  function changeSpeed(next: PlaybackSpeed) {
    speedRef.current = next;
    setSpeed(next);
  }

  // Repeats `tick` until it returns false. The delay is read on every tick so
  // a speed change applies to a run that is already playing.
  function schedule(baseMs: number, tick: () => boolean) {
    stopTimer();
    timerRef.current = window.setTimeout(() => {
      timerRef.current = null;
      if (tick()) schedule(baseMs, tick);
    }, baseMs / speedRef.current);
  }

  function reset(nextPlanner: PlannerName = planner, nextScenario: Scenario = scenario) {
    stopTimer();
    runRef.current = null;
    setRunPhase("none");
    setPlannerResult(emptyResult);
    setPlannedAlgorithm(null);
    setVisibleVisited([]);
    setVisiblePath([]);
    setIsAnimating(false);
    setIsPaused(false);
    setReplayMax(-1);
    setDynamicObstaclePosition(null);
    setReplanCount(0);
    setRobotPosition(nextScenario.start);
    setLocalizationSamples([]);
    setLocalizationStep(0);
    setMetrics({
      algorithm: nextPlanner,
      pathLength: 0,
      nodesVisited: 0,
      currentStep: 0,
      runtimeMs: 0,
      status: "idle",
    });
  }

  function planPath() {
    setLocalizationSamples([]);
    setLocalizationStep(0);
    runRef.current = null;
    setRunPhase("none");
    setReplayMax(-1);

    const { result, runtimeMs } = runPlannerForScenario(planner, displayedScenario);

    setPlannerResult(result);
    setPlannedAlgorithm(planner);
    setVisibleVisited(result.visited);
    setVisiblePath(result.path);
    setMetrics({
      algorithm: planner,
      pathLength: Math.max(result.path.length - 1, 0),
      nodesVisited: result.visited.length,
      currentStep: 0,
      runtimeMs,
      status: result.success ? "complete" : "failed",
    });
  }

  // Animates the planner's search by revealing visited cells one at a time
  // before showing the final path.
  function visualizeSearch() {
    stopTimer();
    runRef.current = null;
    setRunPhase("none");
    setReplayMax(-1);
    setLocalizationSamples([]);
    setLocalizationStep(0);
    const { result, runtimeMs } = runPlannerForScenario(planner, displayedScenario);

    setRobotPosition(scenario.start);
    setPlannerResult(result);
    setPlannedAlgorithm(planner);
    setVisibleVisited([]);
    setVisiblePath([]);
    setIsAnimating(true);

    const baseMetrics = {
      algorithm: planner,
      pathLength: Math.max(result.path.length - 1, 0),
      nodesVisited: result.visited.length,
      // Search visits are not robot movement steps. The robot remains at start.
      currentStep: 0,
      runtimeMs,
    };

    setMetrics({ ...baseMetrics, status: result.success ? "searching" : "failed" });

    if (!result.success) {
      setVisibleVisited(result.visited);
      setIsAnimating(false);
      return;
    }

    let visitedIndex = 0;

    schedule(SEARCH_INTERVAL_MS, () => {
      setVisibleVisited(result.visited.slice(0, visitedIndex + 1));
      setMetrics({
        ...baseMetrics,
        status: visitedIndex === result.visited.length - 1 ? "complete" : "searching",
      });

      visitedIndex++;

      if (visitedIndex >= result.visited.length) {
        setVisiblePath(result.path);
        setIsAnimating(false);
        return false;
      }

      return true;
    });
  }

  function finishRun(run: RunState) {
    run.finished = true;
    setRunPhase("finished");
    stopTimer();
    setIsAnimating(false);
    setIsPaused(false);
  }

  // Advances the robot by one position. Returns false when the run stops.
  function advanceRun(): boolean {
    const run = runRef.current;
    if (!run) return false;

    const currentPosition = run.activePath[run.step];

    if (!currentPosition) {
      finishRun(run);
      return false;
    }

    setRobotPosition(currentPosition);
    setLocalizationStep(run.step);
    run.maxShown = Math.max(run.maxShown, run.step);
    setReplayMax(run.maxShown);

    if (
      run.dynamicMode &&
      !run.obstacleInserted &&
      run.step > 0 &&
      run.step < run.activePath.length - 2
    ) {
      const newObstaclePosition = chooseDynamicObstaclePosition(
        run.activePath,
        run.step,
        run.runtimeScenario
      );

      if (newObstaclePosition) {
        run.obstacleInserted = true;
        run.runtimeScenario = buildScenarioWithDynamicObstacle(
          run.runtimeScenario,
          newObstaclePosition
        );
        setDynamicObstaclePosition(newObstaclePosition);
      }
    }

    const nextPosition = run.activePath[run.step + 1];
    const routeIsBlocked =
      nextPosition && positionListIncludes(run.runtimeScenario.obstacles, nextPosition);

    if (routeIsBlocked) {
      const replanningScenario = createReplanningScenario(run.runtimeScenario, currentPosition);
      const replanRun = runPlannerForScenario(run.planner, replanningScenario);
      run.runtimeMs += replanRun.runtimeMs;

      if (!replanRun.result.success || replanRun.result.path.length === 0) {
        setPlannerResult(replanRun.result);
        setVisibleVisited(replanRun.result.visited);
        setVisiblePath([]);
        setMetrics({
          algorithm: run.planner,
          pathLength: 0,
          nodesVisited: replanRun.result.visited.length,
          currentStep: run.step,
          runtimeMs: run.runtimeMs,
          status: "failed",
        });
        finishRun(run);
        runRef.current = null;
        setRunPhase("none");
        setReplayMax(-1);
        return false;
      }

      run.activePath = replanRun.result.path;
      run.activeVisited = replanRun.result.visited;
      run.step = 0;
      run.maxShown = 0;
      setReplayMax(0);

      setReplanCount((count) => count + 1);
      setPlannerResult(replanRun.result);
      setPlannedAlgorithm(run.planner);
      setVisibleVisited(run.activeVisited);
      setVisiblePath(run.activePath);
      setLocalizationSamples(
        buildLocalizationSamples(
          run.activePath,
          LOCALIZATION_NOISE,
          run.runtimeScenario.rows,
          run.runtimeScenario.cols
        )
      );
      setLocalizationStep(0);
      setMetrics({
        algorithm: run.planner,
        pathLength: Math.max(run.activePath.length - 1, 0),
        nodesVisited: run.activeVisited.length,
        currentStep: 0,
        runtimeMs: run.runtimeMs,
        status: "running",
      });

      return true;
    }

    setMetrics({
      algorithm: run.planner,
      pathLength: Math.max(run.activePath.length - 1, 0),
      nodesVisited: run.activeVisited.length,
      currentStep: run.step,
      runtimeMs: run.runtimeMs,
      status: run.step === run.activePath.length - 1 ? "complete" : "running",
    });

    run.step++;

    if (run.step >= run.activePath.length) {
      finishRun(run);
      return false;
    }

    return true;
  }

  // Animates the robot along the planned path. If no current plan exists,
  // the selected planner runs first.
  function runSimulation() {
    stopTimer();
    const canUseExistingPlan =
      plannerResult.path.length > 0 &&
      plannedAlgorithm === planner &&
      !dynamicMode &&
      !dynamicObstaclePosition;

    const { result, runtimeMs } = canUseExistingPlan
      ? { result: plannerResult, runtimeMs: metrics.runtimeMs }
      : runPlannerForScenario(planner, displayedScenario);

    if (!result.success || result.path.length === 0) {
      runRef.current = null;
      setRunPhase("none");
      setReplayMax(-1);
      setMetrics({
        algorithm: planner,
        pathLength: 0,
        nodesVisited: result.visited.length,
        currentStep: 0,
        runtimeMs,
        status: "failed",
      });
      return;
    }

    runRef.current = {
      planner,
      dynamicMode,
      activePath: result.path,
      activeVisited: result.visited,
      runtimeMs,
      runtimeScenario: displayedScenario,
      obstacleInserted: dynamicObstaclePosition !== null,
      step: 0,
      maxShown: -1,
      finished: false,
    };
    setRunPhase("active");

    setPlannerResult(result);
    setPlannedAlgorithm(planner);
    setIsAnimating(true);
    setIsPaused(false);
    setReplayMax(-1);
    setVisibleVisited(result.visited);
    setVisiblePath(result.path);
    setLocalizationSamples(
      buildLocalizationSamples(
        result.path,
        LOCALIZATION_NOISE,
        displayedScenario.rows,
        displayedScenario.cols
      )
    );
    setLocalizationStep(0);
    setMetrics({
      algorithm: planner,
      pathLength: Math.max(result.path.length - 1, 0),
      nodesVisited: result.visited.length,
      currentStep: 0,
      runtimeMs,
      status: "running",
    });

    schedule(RUN_INTERVAL_MS, advanceRun);
  }

  function pause() {
    const run = runRef.current;
    if (!run || run.finished || isPaused) return;
    stopTimer();
    setIsPaused(true);
    setMetrics((current) => ({ ...current, status: "paused" }));
  }

  function resume() {
    const run = runRef.current;
    if (!run || run.finished) return;
    // run.step already points at the position after the one on screen.
    setIsPaused(false);
    setMetrics((current) => ({ ...current, status: "running" }));
    schedule(RUN_INTERVAL_MS, advanceRun);
  }

  // Shows an already reached position of the current segment again.
  function showStep(index: number) {
    const run = runRef.current;
    if (!run) return;
    const clamped = Math.min(Math.max(index, 0), run.maxShown);
    const position = run.activePath[clamped];
    if (!position) return;
    run.step = clamped + 1;
    setRobotPosition(position);
    setLocalizationStep(clamped);
    setMetrics((current) => ({ ...current, currentStep: clamped }));
  }

  const canStep = runPhase !== "none" && (isPaused || !isAnimating) && replayMax >= 0;
  const shownStep = Math.max(metrics.currentStep, 0);

  function stepBack() {
    if (!canStep) return;
    showStep(shownStep - 1);
  }

  function stepForward() {
    const run = runRef.current;
    if (!run || !canStep) return;
    if (shownStep + 1 <= run.maxShown) {
      showStep(shownStep + 1);
    } else if (!run.finished) {
      // Paused before the end: take the next live step.
      run.step = shownStep + 1;
      if (advanceRun()) {
        setMetrics((current) => ({ ...current, status: "paused" }));
      }
    }
  }

  const canStepForward =
    canStep && (shownStep + 1 <= replayMax || runPhase !== "finished");

  return {
    // state
    displayedScenario,
    robotPosition,
    plannerResult,
    plannedAlgorithm,
    visibleVisited,
    visiblePath,
    isAnimating,
    isPaused,
    dynamicObstaclePosition,
    replanCount,
    metrics,
    localizationSamples,
    localizationStep,
    speed,
    replayMax,
    canStep,
    canStepBack: canStep && shownStep > 0,
    canStepForward,
    // actions
    reset,
    planPath,
    visualizeSearch,
    runSimulation,
    pause,
    resume,
    stepBack,
    stepForward,
    showStep,
    changeSpeed,
  };
}
