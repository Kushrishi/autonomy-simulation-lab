import type {
  LocalizationMetrics,
  LocalizationSample,
} from "../simulation/types";

type LocalizationPanelProps = {
  sample?: LocalizationSample;
  metrics: LocalizationMetrics;
};

function formatPosition(position: { row: number; col: number }): string {
  return `(${position.row.toFixed(2)}, ${position.col.toFixed(2)})`;
}

const emptyRows = [
  "True position",
  "Noisy measured",
  "Smoothed estimate",
  "Range LS estimate",
  "Kalman estimate",
  "Smoothing RMSE",
  "Range LS RMSE",
  "Kalman RMSE",
];

export default function LocalizationPanel({
  sample,
  metrics,
}: LocalizationPanelProps) {
  const rows: [string, string][] = sample
    ? [
        ["True position", formatPosition(sample.truePosition)],
        ["Noisy measured", formatPosition(sample.measuredPosition)],
        ["Smoothed estimate", formatPosition(sample.estimatedPosition)],
        ["Range LS estimate", formatPosition(sample.rangeEstimatedPosition)],
        ["Kalman estimate", formatPosition(sample.kalmanEstimatedPosition)],
        ["Range observations", String(sample.rangeObservations.length)],
        ["Smoothing error", metrics.currentError.toFixed(3)],
        ["Range LS error", metrics.rangeCurrentError.toFixed(3)],
        ["Kalman error", metrics.kalmanCurrentError.toFixed(3)],
        ["Smoothing RMSE", metrics.rmse.toFixed(3)],
        ["Range LS RMSE", metrics.rangeRmse.toFixed(3)],
        ["Kalman RMSE", metrics.kalmanRmse.toFixed(3)],
      ]
    : emptyRows.map((label) => [label, ""]);

  return (
    <section className="panel">
      <h2>GNSS-Inspired Localization</h2>

      {sample ? null : (
        <p className="empty-hint">
          No estimates yet. Run the simulation to generate GNSS-inspired noisy
          measurements, beacon range observations, least-squares estimates,
          Kalman estimates and error metrics.
        </p>
      )}

      {rows.map(([label, value]) => (
        <div className="metric-row" key={label}>
          <span>{label}</span>
          <strong className={sample ? undefined : "metric-empty"}>
            {sample ? value : "—"}
          </strong>
        </div>
      ))}

      <p className="panel-note">
        Positions and errors use grid-cell units. Errors and RMSE are simulator
        diagnostics using known ground truth, over the displayed segment through
        the current step. Replanning restarts the estimators and metrics.
        The measured position simulates noisy position fixes. The smoothed
        estimate applies simple temporal smoothing, the range LS estimate solves
        an unweighted nonlinear parametric least-squares problem from
        beacon-style range observations, and the Kalman estimate applies a
        constant-velocity prediction/update filter over time.
      </p>
    </section>
  );
}