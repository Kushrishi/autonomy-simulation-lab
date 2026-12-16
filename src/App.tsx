import { useEffect, useMemo, useRef, useState } from "react";
import ControlPanel from "./components/ControlPanel";
import Legend from "./components/Legend";
import LocalizationPanel from "./components/LocalizationPanel";
import MobileActionBar from "./components/MobileActionBar";
import PlannerComparisonPanel from "./components/PlannerComparisonPanel";
import PlaybackControls from "./components/PlaybackControls";
import ProjectBand from "./components/ProjectBand";
import ScenarioEditorPanel from "./components/ScenarioEditorPanel";
import SensorPanel from "./components/SensorPanel";
import SimulatorGrid from "./components/SimulatorGrid";
import TelemetryExportPanel from "./components/TelemetryExportPanel";
import TelemetryStrip from "./components/TelemetryStrip";
import { useSimulation } from "./hooks/useSimulation";
import { calculateLocalizationMetrics } from "./localization/localization";
import { getRangeSensorReadings } from "./sensors/rangeSensor";
import { applyEditorTool } from "./simulation/scenarioEdit";
import { decodeHash, encodeHash, type HashState } from "./simulation/scenarioHash";
import { validateImportedScenario } from "./simulation/scenarioImport";
import { defaultScenario, scenarios } from "./simulation/scenarios";
import type { EditorTool, PlannerName, Position, Scenario } from "./simulation/types";

function readInitialHash(): HashState {
  if (typeof window === "undefined") return {};
  return decodeHash(window.location.hash, scenarios);
}

function isBuiltInName(name: string): boolean {
  return scenarios.some((scenario) => scenario.name === name);
}

function App() {
  const [initialHash] = useState(readInitialHash);

  const [selectedScenario, setSelectedScenario] = useState<Scenario>(
    initialHash.scenario ?? defaultScenario
  );
  const [selectedPlanner, setSelectedPlanner] = useState<PlannerName>(
    initialHash.planner ?? "BFS"
  );
  const [dynamicObstacleMode, setDynamicObstacleMode] = useState(
    initialHash.dynamic ?? false
  );
  const [selectedEditorTool, setSelectedEditorTool] = useState<EditorTool>("obstacle");
  const [customScenario, setCustomScenario] = useState<Scenario | null>(
    initialHash.scenario && !isBuiltInName(initialHash.scenario.name)
      ? initialHash.scenario
      : null
  );
  const [importError, setImportError] = useState<string | null>(null);

  const sim = useSimulation({
    scenario: selectedScenario,
    planner: selectedPlanner,
    dynamicMode: dynamicObstacleMode,
  });

  const resetRef = useRef(sim.reset);
  useEffect(() => {
    resetRef.current = sim.reset;
  });

  const {
    displayedScenario,
    robotPosition,
    isAnimating,
    metrics,
    localizationSamples,
    localizationStep,
    visiblePath,
    visibleVisited,
  } = sim;

  const currentLocalizationSample = localizationSamples[localizationStep];
  const localizationMetrics = calculateLocalizationMetrics(
    localizationSamples,
    localizationStep
  );

  // Sensor readings follow the robot, so the sensor panel updates during movement.
  const sensorReadings = useMemo(
    () => getRangeSensorReadings(displayedScenario, robotPosition, 5),
    [displayedScenario, robotPosition]
  );

  const scenarioOptions = useMemo(
    () => (customScenario ? [customScenario, ...scenarios] : scenarios),
    [customScenario]
  );

  // Opening a different shared link in the same tab replaces the setup.
  useEffect(() => {
    function handleHashChange() {
      const next = decodeHash(window.location.hash, scenarios);
      if (next.scenario) {
        if (!isBuiltInName(next.scenario.name)) setCustomScenario(next.scenario);
        setSelectedScenario(next.scenario);
      }
      if (next.planner) setSelectedPlanner(next.planner);
      if (next.dynamic !== undefined) setDynamicObstacleMode(next.dynamic);
      resetRef.current(next.planner, next.scenario);
    }
    window.addEventListener("hashchange", handleHashChange);
    return () => window.removeEventListener("hashchange", handleHashChange);
  }, []);

  // Keep the scenario, planner and dynamic mode in the URL hash so a link
  // reopens the same setup.
  useEffect(() => {
    const hash = encodeHash(selectedScenario, selectedPlanner, dynamicObstacleMode, scenarios);
    if (window.location.hash !== hash) {
      window.history.replaceState(null, "", hash);
    }
  }, [selectedScenario, selectedPlanner, dynamicObstacleMode]);

  function loadScenario(nextScenario: Scenario) {
    setSelectedScenario(nextScenario);
    sim.reset(selectedPlanner, nextScenario);
  }

  function handleScenarioChange(scenarioName: string) {
    loadScenario(
      scenarioOptions.find((scenario) => scenario.name === scenarioName) ?? defaultScenario
    );
  }

  function handlePlannerChange(planner: PlannerName) {
    setSelectedPlanner(planner);
    sim.reset(planner, selectedScenario);
  }

  function handleDynamicObstacleModeToggle() {
    if (isAnimating) return;
    setDynamicObstacleMode((currentValue) => !currentValue);
    sim.reset(selectedPlanner, selectedScenario);
  }

  function handleCellEdit(position: Position) {
    if (isAnimating) return;
    const nextScenario = applyEditorTool(selectedScenario, selectedEditorTool, position);
    if (nextScenario) loadScenario(nextScenario);
  }

  function handleExportScenario() {
    const scenarioJson = JSON.stringify(selectedScenario, null, 2);
    const blob = new Blob([scenarioJson], { type: "application/json" });

    const safeName =
      selectedScenario.name
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "") || "custom-scenario";

    const url = window.URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${safeName}.json`;
    link.click();
    window.URL.revokeObjectURL(url);
  }

  function handleImportFile(file: File) {
    const reader = new FileReader();

    reader.onload = () => {
      let parsedJson: unknown;
      try {
        parsedJson = JSON.parse(String(reader.result));
      } catch {
        setImportError(`"${file.name}" is not valid JSON. Check for a missing comma or bracket.`);
        return;
      }

      const validation = validateImportedScenario(parsedJson);
      if (!validation.scenario) {
        setImportError(`"${file.name}": ${validation.error}`);
        return;
      }

      const importedScenario = validation.scenario;
      const scenarioToLoad = {
        ...importedScenario,
        name: importedScenario.name.startsWith("Custom:")
          ? importedScenario.name
          : `Custom: ${importedScenario.name}`,
      };

      setImportError(null);
      setCustomScenario(scenarioToLoad);
      loadScenario(scenarioToLoad);
    };

    reader.onerror = () => {
      setImportError(`Could not read "${file.name}".`);
    };

    reader.readAsText(file);
  }

  const actionProps = {
    isAnimating,
    onPlanPath: sim.planPath,
    onVisualizeSearch: sim.visualizeSearch,
    onAnimate: sim.runSimulation,
    onReset: () => sim.reset(selectedPlanner, selectedScenario),
  };

  return (
    <>
      <main className="app-shell">
        <ProjectBand />

        <header className="hero">
          <p className="eyebrow">Navigation &amp; Replay</p>
          <h1>Route planner</h1>
          <p className="subtitle">
            Compare path planners, add noisy measurements and inspect
            localization estimates in an interactive grid environment.
          </p>
          <p className="hero-links">
            By <a href="https://kushrishi.com/projects/navigation-replay">Kush Rishi</a>
            {" · "}
            <a href="https://github.com/Kushrishi/navigation-replay">Code</a>
          </p>
        </header>

        <div className="dashboard">
          <section className="simulator-card" aria-labelledby="scenario-heading">
            <div className="card-header">
              <h2 id="scenario-heading">{selectedScenario.name}</h2>
              <p>
                Compare BFS, A*, and Dijkstra path planning across configurable weighted
                navigation environments.
              </p>
            </div>

            <SimulatorGrid
              scenario={displayedScenario}
              robotPosition={robotPosition}
              path={visiblePath}
              visited={visibleVisited}
              sensorReadings={sensorReadings}
              localizationSample={currentLocalizationSample}
              onCellClick={handleCellEdit}
              editingDisabled={isAnimating}
              dynamicObstaclePosition={sim.dynamicObstaclePosition}
            />

            <PlaybackControls
              isRunning={isAnimating && !sim.isPaused && metrics.status === "running"}
              isPaused={sim.isPaused}
              canStepBack={sim.canStepBack}
              canStepForward={sim.canStepForward}
              canScrub={sim.canStep}
              currentStep={metrics.currentStep}
              maxStep={sim.replayMax}
              speed={sim.speed}
              onPause={sim.pause}
              onResume={sim.resume}
              onStepBack={sim.stepBack}
              onStepForward={sim.stepForward}
              onScrub={sim.showStep}
              onSpeedChange={sim.changeSpeed}
            />

            <TelemetryStrip
              metrics={metrics}
              replanCount={sim.replanCount}
              dynamicObstacleMode={dynamicObstacleMode}
              dynamicObstaclePosition={sim.dynamicObstaclePosition}
            />

            <Legend />
          </section>

          <div className="sidebar">
            <ControlPanel
              scenarios={scenarioOptions}
              selectedScenarioName={selectedScenario.name}
              selectedPlanner={selectedPlanner}
              onScenarioChange={handleScenarioChange}
              onPlannerChange={handlePlannerChange}
              {...actionProps}
            />

            <section className="panel" aria-labelledby="dynamic-heading">
              <h2 id="dynamic-heading">Dynamic Obstacles</h2>
              <p className="panel-description">
                Insert an obstacle on the route while the robot moves, then replan
                from the robot&apos;s current position.
              </p>

              <button
                type="button"
                className={`secondary-button ${dynamicObstacleMode ? "active-mode-button" : ""}`}
                aria-pressed={dynamicObstacleMode}
                disabled={isAnimating}
                onClick={handleDynamicObstacleModeToggle}
              >
                {dynamicObstacleMode ? "Dynamic Mode On" : "Dynamic Mode Off"}
              </button>

              <p className="control-note">
                When enabled, a new obstacle can appear on the robot&apos;s planned route.
                The simulator detects the blocked route, replans, and continues toward the
                goal when a valid alternate path exists.
              </p>
            </section>

            <ScenarioEditorPanel
              selectedTool={selectedEditorTool}
              isAnimating={isAnimating}
              importError={importError}
              onToolChange={setSelectedEditorTool}
              onExport={handleExportScenario}
              onImportFile={handleImportFile}
            />
          </div>
        </div>

        <div className="dashboard-grid">
          <SensorPanel readings={sensorReadings} />

          <LocalizationPanel
            sample={currentLocalizationSample}
            metrics={localizationMetrics}
          />

          <TelemetryExportPanel
            scenario={{ ...displayedScenario, start: visiblePath[0] ?? displayedScenario.start }}
            algorithm={sim.plannedAlgorithm ?? selectedPlanner}
            metrics={metrics}
            path={visiblePath}
            visited={visibleVisited}
            localizationSamples={localizationSamples.slice(0, localizationStep + 1)}
          />

          <PlannerComparisonPanel scenario={displayedScenario} />
        </div>

        <MobileActionBar {...actionProps} />
      </main>
    </>
  );
}

export default App;
