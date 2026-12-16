import { useId, useRef, type ChangeEvent } from "react";
import type { EditorTool } from "../simulation/types";

const tools: { tool: EditorTool; label: string }[] = [
  { tool: "start", label: "Start" },
  { tool: "goal", label: "Goal" },
  { tool: "obstacle", label: "Obstacle" },
  { tool: "rough", label: "Rough" },
  { tool: "slow", label: "Slow" },
  { tool: "clear", label: "Clear" },
];

type ScenarioEditorPanelProps = {
  selectedTool: EditorTool;
  isAnimating: boolean;
  importError: string | null;
  onToolChange: (tool: EditorTool) => void;
  onExport: () => void;
  onImportFile: (file: File) => void;
};

export default function ScenarioEditorPanel({
  selectedTool,
  isAnimating,
  importError,
  onToolChange,
  onExport,
  onImportFile,
}: ScenarioEditorPanelProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const errorId = useId();

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    const input = event.currentTarget;
    const file = input.files?.[0];
    if (file) onImportFile(file);
    input.value = "";
  }

  return (
    <section className="panel" aria-labelledby="editor-heading">
      <h2 id="editor-heading">Scenario Editor</h2>
      <p className="panel-description">
        Pick a tool, then click a grid cell or use the grid&apos;s keyboard controls.
      </p>

      <div className="segmented editor-tools" role="group" aria-label="Editor tool">
        {tools.map(({ tool, label }) => (
          <button
            type="button"
            key={tool}
            aria-pressed={selectedTool === tool}
            className={`editor-tool-button ${selectedTool === tool ? "active-editor-tool" : ""}`}
            disabled={isAnimating}
            onClick={() => onToolChange(tool)}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="editor-actions">
        <button
          type="button"
          className="secondary-button"
          disabled={isAnimating}
          onClick={onExport}
        >
          Export Scenario
        </button>

        <button
          type="button"
          className="secondary-button"
          disabled={isAnimating}
          aria-describedby={importError ? errorId : undefined}
          onClick={() => fileInputRef.current?.click()}
        >
          Import Scenario
        </button>

        <input
          ref={fileInputRef}
          className="hidden-file-input"
          type="file"
          accept="application/json,.json"
          tabIndex={-1}
          aria-hidden="true"
          onChange={handleChange}
        />
      </div>

      <div id={errorId} className="form-error-slot" role="alert">
        {importError ? (
          <p className="form-error">
            Import failed. {importError}
          </p>
        ) : null}
      </div>
    </section>
  );
}
