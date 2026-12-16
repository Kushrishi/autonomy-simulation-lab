import type { Position, SimulationMetrics } from "../simulation/types";

type TelemetryStripProps = {
  metrics: SimulationMetrics;
  replanCount: number;
  dynamicObstacleMode: boolean;
  dynamicObstaclePosition: Position | null;
};

// The single telemetry readout for the current plan and run.
export default function TelemetryStrip({
  metrics,
  replanCount,
  dynamicObstacleMode,
  dynamicObstaclePosition,
}: TelemetryStripProps) {
  return (
    <section className="telemetry" aria-labelledby="telemetry-heading">
      <h2 id="telemetry-heading" className="visually-hidden">Telemetry</h2>
      <div className="telemetry-strip">
        <div className="telemetry-pill" role="status">
          <span>Status</span>
          <strong className={`status-value status-${metrics.status}`}>{metrics.status}</strong>
        </div>
        <div className="telemetry-pill">
          <span>Planner</span>
          <strong>{metrics.algorithm}</strong>
        </div>
        <div className="telemetry-pill">
          <span>Step</span>
          <strong>{metrics.currentStep} / {metrics.pathLength}</strong>
        </div>
        <div className="telemetry-pill">
          <span>Nodes visited</span>
          <strong>{metrics.nodesVisited}</strong>
        </div>
        <div className="telemetry-pill">
          <span>Planning time</span>
          <strong>{metrics.runtimeMs.toFixed(2)} ms</strong>
        </div>
        <div className="telemetry-pill">
          <span>Replans</span>
          <strong>{replanCount}</strong>
        </div>
        <div className="telemetry-pill">
          <span>Dynamic mode</span>
          <strong>{dynamicObstacleMode ? "On" : "Off"}</strong>
        </div>
        <div className="telemetry-pill">
          <span>Dynamic obstacle</span>
          <strong>
            {dynamicObstaclePosition
              ? `(${dynamicObstaclePosition.row}, ${dynamicObstaclePosition.col})`
              : "None"}
          </strong>
        </div>
      </div>
    </section>
  );
}
