import { playbackSpeeds, type PlaybackSpeed } from "../hooks/useSimulation";

type PlaybackControlsProps = {
  isRunning: boolean;
  isPaused: boolean;
  canStepBack: boolean;
  canStepForward: boolean;
  canScrub: boolean;
  currentStep: number;
  maxStep: number;
  speed: PlaybackSpeed;
  onPause: () => void;
  onResume: () => void;
  onStepBack: () => void;
  onStepForward: () => void;
  onScrub: (step: number) => void;
  onSpeedChange: (speed: PlaybackSpeed) => void;
};

export default function PlaybackControls({
  isRunning,
  isPaused,
  canStepBack,
  canStepForward,
  canScrub,
  currentStep,
  maxStep,
  speed,
  onPause,
  onResume,
  onStepBack,
  onStepForward,
  onScrub,
  onSpeedChange,
}: PlaybackControlsProps) {
  return (
    <div className="playback" role="group" aria-label="Playback">
      <button
        type="button"
        className="ghost-button"
        onClick={isPaused ? onResume : onPause}
        disabled={!isRunning && !isPaused}
      >
        {isPaused ? "Resume" : "Pause"}
      </button>
      <button
        type="button"
        className="ghost-button icon-button"
        onClick={onStepBack}
        disabled={!canStepBack}
        aria-label="Step back"
        title="Step back"
      >
        <span aria-hidden="true">&#9664;</span>
      </button>
      <button
        type="button"
        className="ghost-button icon-button"
        onClick={onStepForward}
        disabled={!canStepForward}
        aria-label="Step forward"
        title="Step forward"
      >
        <span aria-hidden="true">&#9654;</span>
      </button>
      <label className="playback-scrub">
        <span className="visually-hidden">Replay step</span>
        <input
          type="range"
          min={0}
          max={Math.max(maxStep, 0)}
          step={1}
          value={canScrub ? Math.min(currentStep, maxStep) : 0}
          disabled={!canScrub || maxStep < 1}
          onChange={(event) => onScrub(Number(event.target.value))}
        />
      </label>
      <label className="playback-speed">
        <span>Speed</span>
        <select
          value={speed}
          onChange={(event) => onSpeedChange(Number(event.target.value) as PlaybackSpeed)}
        >
          {playbackSpeeds.map((option) => (
            <option key={option} value={option}>
              {option}x
            </option>
          ))}
        </select>
      </label>
      <p className="playback-hint">
        {isRunning || isPaused || canScrub
          ? "Pause to step through the run. After a run, drag the slider to replay it."
          : "Run the simulation to use pause, step and replay."}
      </p>
    </div>
  );
}
