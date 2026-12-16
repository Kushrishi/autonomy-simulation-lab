const items: { className: string; label: string; mark?: string }[] = [
  { className: "robot-swatch", label: "Robot" },
  { className: "start-swatch", label: "Start", mark: "S" },
  { className: "goal-swatch", label: "Goal", mark: "G" },
  { className: "obstacle-swatch", label: "Obstacle" },
  { className: "dynamic-swatch", label: "Dynamic obstacle" },
  { className: "visited-swatch", label: "Visited" },
  { className: "path-swatch", label: "Path" },
  { className: "rough-swatch", label: "Rough" },
  { className: "slow-swatch", label: "Slow" },
  { className: "sensor-swatch", label: "Sensor ray" },
  { className: "measured-swatch", label: "Measured", mark: "M" },
  { className: "estimated-swatch", label: "Estimated", mark: "E" },
];

export default function Legend() {
  return (
    <ul className="legend" aria-label="Grid legend">
      {items.map((item) => (
        <li key={item.label}>
          <span className={`legend-swatch ${item.className}`} aria-hidden="true">
            {item.mark}
          </span>
          {item.label}
        </li>
      ))}
    </ul>
  );
}
