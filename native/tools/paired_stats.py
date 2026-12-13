"""Distribution-free statistics for paired benchmark runs (standard library only).

Every interval here is exact under its stated assumption and needs no normality:

* median_ci: order-statistic interval for the median of paired differences.
  Assumes only independent pairs from a continuous distribution.
* hodges_lehmann / hodges_lehmann_ci: Walsh-average estimator with the interval
  inverted from the exact Wilcoxon signed-rank null distribution. Additionally
  assumes the paired differences are symmetric about their center.
* sign_test_p / wilcoxon_p: exact two-sided p-values for "no shift".

The experimental unit is one paired run, never one frame: frames inside a run
share the process, cache and scheduler state and are not independent.
"""

from __future__ import annotations

import math
from functools import lru_cache


def _check(values):
    values = [float(v) for v in values]
    if not values or not all(math.isfinite(v) for v in values):
        raise ValueError("need finite paired differences")
    return values


def median(values):
    values = sorted(_check(values))
    n, mid = len(values), len(values) // 2
    return values[mid] if n % 2 else (values[mid - 1] + values[mid]) / 2


def _binomial_cdf(k, n):
    """P(Bin(n, 1/2) <= k), exact with integers."""
    if k < 0:
        return 0.0
    return sum(math.comb(n, i) for i in range(min(k, n) + 1)) / 2**n


def median_ci(values, confidence=0.95):
    """Exact order-statistic CI for the median; returns (low, high, coverage).

    Coverage is the achieved (conservative) level, which is at least
    ``confidence`` whenever an interval exists. Returns None for samples too
    small to reach the requested level (n < 6 at 95%).
    """
    values = sorted(_check(values))
    n, alpha = len(values), 1 - confidence
    k = 0
    while _binomial_cdf(k, n) <= alpha / 2:
        k += 1
    # k order statistics are excluded from each tail: interval [x_(k), x_(n-k+1)].
    if k == 0:
        return None
    coverage = 1 - 2 * _binomial_cdf(k - 1, n)
    return values[k - 1], values[n - k], coverage


@lru_cache(maxsize=None)
def _signed_rank_counts(n):
    """Number of sign assignments giving each signed-rank sum T+ (0..n(n+1)/2)."""
    counts = [1]
    for rank in range(1, n + 1):
        grown = counts + [0] * rank
        for t, c in enumerate(counts):
            grown[t + rank] += c
        counts = grown
    return tuple(counts)


def _signed_rank_cdf(t, n):
    counts = _signed_rank_counts(n)
    if t < 0:
        return 0.0
    return sum(counts[: min(t, len(counts) - 1) + 1]) / 2**n


def walsh_averages(values):
    values = _check(values)
    return sorted(
        (values[i] + values[j]) / 2
        for i in range(len(values))
        for j in range(i, len(values))
    )


def hodges_lehmann(values):
    return median(walsh_averages(values))


def hodges_lehmann_ci(values, confidence=0.95):
    """Exact Wilcoxon-inverted CI for the pseudo-median; (low, high, coverage)."""
    values = _check(values)
    n, alpha = len(values), 1 - confidence
    if n > 300:
        raise ValueError("exact signed-rank distribution bounded to 300 pairs")
    walsh = walsh_averages(values)
    k = 0
    while _signed_rank_cdf(k, n) <= alpha / 2:
        k += 1
    if k == 0:
        return None
    coverage = 1 - 2 * _signed_rank_cdf(k - 1, n)
    return walsh[k - 1], walsh[len(walsh) - k], coverage


def sign_test_p(values):
    """Exact two-sided sign test; zero differences are dropped."""
    nonzero = [v for v in _check(values) if v != 0]
    n = len(nonzero)
    if n == 0:
        return 1.0
    smaller = min(sum(v > 0 for v in nonzero), sum(v < 0 for v in nonzero))
    return min(1.0, 2 * _binomial_cdf(smaller, n))


def wilcoxon_p(values):
    """Exact two-sided Wilcoxon signed-rank p; None if zeros or tied magnitudes."""
    values = _check(values)
    magnitudes = [abs(v) for v in values]
    if 0 in magnitudes or len(set(magnitudes)) != len(magnitudes):
        return None
    ranks = {m: r for r, m in enumerate(sorted(magnitudes), start=1)}
    n = len(values)
    t_plus = sum(ranks[abs(v)] for v in values if v > 0)
    smaller = min(t_plus, n * (n + 1) // 2 - t_plus)
    return min(1.0, 2 * _signed_rank_cdf(smaller, n))


def summarize_log_ratios(log_ratios, confidence=0.95):
    """Summarize ln(candidate/baseline) per pair as percent reductions.

    reduction = 100 * (1 - candidate/baseline). The transform is monotone, so
    order-statistic and Walsh-average intervals map exactly; a negative
    reduction means the candidate was slower.
    """
    log_ratios = _check(log_ratios)

    def reduction(x):
        return 100 * (1 - math.exp(x))

    def interval(ci):
        if ci is None:
            return None
        low, high, coverage = ci
        # A larger log ratio is a smaller reduction, so the ends swap.
        return {
            "low_percent": reduction(high),
            "high_percent": reduction(low),
            "achieved_coverage": coverage,
        }

    return {
        "pairs": len(log_ratios),
        "candidate_faster_pairs": sum(x < 0 for x in log_ratios),
        "median_reduction_percent": reduction(median(log_ratios)),
        "median_ci": interval(median_ci(log_ratios, confidence)),
        "hodges_lehmann_reduction_percent": reduction(hodges_lehmann(log_ratios)),
        "hodges_lehmann_ci": interval(hodges_lehmann_ci(log_ratios, confidence)),
        "min_reduction_percent": reduction(max(log_ratios)),
        "max_reduction_percent": reduction(min(log_ratios)),
        "sign_test_p": sign_test_p(log_ratios),
        "wilcoxon_p": wilcoxon_p(log_ratios),
        "requested_confidence": confidence,
    }
