"""Claim rules of the speed-claim comparison, and the planted slowdown patch."""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import busy_loop_patch
import paired_stats as s
import speed_claim_comparison as c


def test_claim_follows_interval_sign():
    assert c._claim({"low_percent": 1.0, "high_percent": 5.0}) == "faster"
    assert c._claim({"low_percent": -5.0, "high_percent": -1.0}) == "slower"
    assert c._claim({"low_percent": -1.0, "high_percent": 1.0}) is None


def test_signed_rank_interval_can_claim_where_median_interval_cannot():
    # 8 of 10 pairs slower (positive log ratio), two small faster pairs.
    ratios = [0.08, 0.07, 0.09, 0.06, 0.1, 0.075, 0.085, 0.065, -0.01, -0.005]
    summary = s.summarize_log_ratios(ratios)
    assert c._claim(summary["median_ci"]) is None
    assert c._claim(summary["hodges_lehmann_ci"]) == "slower"


def test_busy_loop_patch_inserts_once():
    root = Path(tempfile.mkdtemp())
    source = root / "native/src/inference.cpp"
    source.parent.mkdir(parents=True)
    source.write_text("a\n" + busy_loop_patch.ANCHOR + "b\n")
    sys.argv = ["busy_loop_patch.py", str(root)]
    busy_loop_patch.main()
    text = source.read_text()
    assert text.count("ASL_BUSY_ITERS") == 2
    assert text.index("ASL_BUSY_ITERS") < text.index(busy_loop_patch.ANCHOR)


def main():
    test_claim_follows_interval_sign()
    test_signed_rank_interval_can_claim_where_median_interval_cannot()
    test_busy_loop_patch_inserts_once()
    print("speed claim rule checks passed")


if __name__ == "__main__":
    main()
