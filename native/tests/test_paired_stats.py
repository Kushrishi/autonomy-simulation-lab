"""Exact paired statistics against independently computed reference values.

Reference p-values were computed with scipy.stats.wilcoxon(method="exact") and
scipy.stats.binomtest; interval ends follow the published order-statistic and
Walsh-average constructions (e.g. Hollander, Wolfe & Chicken, ch. 3).
"""

import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import paired_benchmark
import paired_stats as s

X = [0.8, -0.3, 1.9, 2.4, 0.05, 1.1, -0.7, 1.6, 0.9, 1.25]


def close(a, b, tol=1e-12):
    return abs(a - b) <= tol


def main():
    # Exact two-sided p-values (scipy: 0.01953125 and 0.109375).
    assert close(s.wilcoxon_p(X), 0.01953125)
    assert close(s.sign_test_p(X), 0.109375)
    # Ties or zeros make the exact signed-rank distribution inapplicable.
    assert s.wilcoxon_p([1.0, -1.0, 2.0, 3.0, 4.0, 5.0]) is None
    assert s.wilcoxon_p([0.0, 1.0, 2.0, 3.0, 4.0, 5.0]) is None

    # Hodges-Lehmann estimate and its exact 95% interval W(9)..W(47) for n=10.
    assert close(s.hodges_lehmann(X), 0.95)
    low, high, coverage = s.hodges_lehmann_ci(X)
    assert close(low, 0.2) and close(high, 1.6)
    assert close(coverage, 1 - 2 * 25 / 1024)  # P(T+ <= 8) = 25/1024 for n=10

    # Order-statistic median interval: n=30 at 95% is x(10)..x(21).
    low, high, coverage = s.median_ci(list(range(1, 31)))
    assert (low, high) == (10, 21) and close(coverage, 0.9572260547429323)
    assert s.median_ci([1, 2, 3, 4, 5]) is None  # n=5 cannot reach 95%
    assert s.median_ci([1, 2, 3, 4, 5, 6])[:2] == (1, 6)

    # Achieved coverage is attained in simulation (a check that can fail).
    rng = random.Random(7)
    trials = 3000
    hits_median = hits_hl = 0
    for _ in range(trials):
        sample = [rng.gauss(0, 1) for _ in range(15)]
        lo, hi, _ = s.median_ci(sample)
        hits_median += lo <= 0 <= hi
        lo, hi, _ = s.hodges_lehmann_ci(sample)
        hits_hl += lo <= 0 <= hi
    assert abs(hits_median / trials - s.median_ci(sample)[2]) < 0.015
    assert abs(hits_hl / trials - s.hodges_lehmann_ci(sample)[2]) < 0.015

    # Percent-reduction mapping: candidate half the time -> 50% reduction and
    # interval ends swap because a larger log ratio is a smaller reduction.
    ratios = [math.log(r) for r in (0.5, 0.48, 0.52, 0.49, 0.51, 0.5, 0.47, 0.53)]
    summary = s.summarize_log_ratios(ratios)
    assert close(summary["median_reduction_percent"], 50.0, 1e-9)
    ci = summary["median_ci"]
    assert ci["low_percent"] < 50 < ci["high_percent"]
    assert close(ci["low_percent"], 47.0, 1e-9) and close(ci["high_percent"], 53.0, 1e-9)
    assert summary["candidate_faster_pairs"] == 8
    slower = s.summarize_log_ratios([-x for x in ratios])
    assert slower["median_reduction_percent"] < 0 and slower["candidate_faster_pairs"] == 0

    for bad in ([], [float("nan")], [1.0, float("inf")]):
        try:
            s.median(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("non-finite input accepted")

    # Balanced, seeded order plans.
    for pairs in (6, 7, 30):
        orders = paired_benchmark.plan_orders(pairs, 123)
        assert orders == paired_benchmark.plan_orders(pairs, 123)
        assert orders.count("AB") == pairs // 2 and len(orders) == pairs
    assert paired_benchmark.plan_orders(30, 1) != paired_benchmark.plan_orders(30, 2)
    # The trust-report/1 record restates the published KITTI result.
    import json
    published = json.loads((Path(__file__).resolve().parents[2] / "docs" / "assets"
                            / "paired-benchmark" / "kitti-v0v2.json").read_text())
    trust = paired_benchmark.trust_report(published)
    assert trust["format"] == "trust-report/1" and trust["kind"] == "run"
    claims = {c["id"]: c for c in trust["claims"]}
    pre = claims["preprocess"]
    assert pre["status"] == "shown" and pre["value"]["text"] == "80.1"
    assert (pre["range"]["low"]["text"], pre["range"]["high"]["text"]) == ("78.8", "80.8")
    assert claims["whole-run"]["range"]["low"]["text"] == "10.2"
    assert claims["decode"]["status"] == "unclear"
    assert claims["output-parity"]["status"] == "shown"
    assert claims["output-parity"]["value"]["value"] == 80
    print("paired statistics checks passed")


if __name__ == "__main__":
    main()
