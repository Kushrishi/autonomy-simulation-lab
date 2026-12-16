import { ActionButtons } from "./ControlPanel";

type MobileActionBarProps = {
  isAnimating: boolean;
  onPlanPath: () => void;
  onVisualizeSearch: () => void;
  onAnimate: () => void;
  onReset: () => void;
};

// Sticky bottom bar on phones so Run and Reset stay reachable next to the
// grid. Hidden on wider screens, where the sidebar shows the same buttons.
export default function MobileActionBar(props: MobileActionBarProps) {
  return (
    <div className="mobile-action-bar" role="group" aria-label="Simulation actions">
      <ActionButtons {...props} />
    </div>
  );
}
