"""A worst case bound for a rate whose events sit in few clusters.

A percentile bootstrap over clusters is too narrow when the events of a cell sit in a few
clusters: each draw can only repeat or drop those clusters, so the spread of the draws
understates the spread of the rate. The repository bounds a rate with no event by min(1, 3k/G),
with k the largest n of one cluster and G the n of the rate (estimate_ratio in
scripts/multimodal_injection/arp_report.py), which is 3/P for P clusters of equal n. cluster_bound
extends that rule to a rate whose events sit in at least one and fewer than MIN_EVENT_CLUSTERS
clusters, so the bound does not fall when one event is seen where none was.

The data: per resampled factor of a rate, a Factor holds the count of clusters with at least one
event, the count of clusters with at least one sample that is not an event, and the largest n of
one cluster. sparse_limits turns the factors of a rate into its sparse bound.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from math import exp

MIN_EVENT_CLUSTERS = 5
"""A post hoc choice of 2026-12-09, the same number as MIN_PROMPTS of scripts/v2/event_stats.py:
a cell whose events sit in fewer clusters than this also gets the sparse bound."""
ZERO_EVENT_FACTOR = 3.0
"""The factor of the bound at zero events: 3k/G, the rule of the repository."""


@dataclass(frozen=True)
class Factor:
    """The clusters of one resampled factor of a rate."""

    hit_clusters: int
    """Clusters that hold at least one event."""
    miss_clusters: int
    """Clusters that hold at least one sample that is not an event."""
    largest: int
    """The largest n of one cluster."""


def poisson_cdf(h: int, mean: float) -> float:
    """P(X <= h) for X a Poisson count with this mean."""
    term = total = exp(-mean)
    for k in range(1, h + 1):
        term *= mean / k
        total += term
    return total


def poisson_upper(h: int, level: float = 0.95) -> float:
    """The one sided upper limit at this level for the mean of a Poisson count when h was
    observed: the mean m at which P(X <= h) is 1 minus level, found by bisection."""
    if h < 0 or not 0.0 < level < 1.0:
        raise ValueError(f"poisson_upper needs h >= 0 and 0 < level < 1, got {h} and {level}")
    alpha = 1.0 - level
    low, high = 0.0, 1.0
    while poisson_cdf(h, high) > alpha:
        low, high = high, 2.0 * high
    for _ in range(200):
        middle = (low + high) / 2.0
        if poisson_cdf(h, middle) > alpha:
            low = middle
        else:
            high = middle
    return high


def cluster_bound(event_clusters: int, largest: int, total: int) -> float:
    """min(1, L * largest / total), with L exactly 3 when event_clusters is 0 and
    poisson_upper(event_clusters) otherwise. largest is the largest n of one cluster and total the
    n of the rate.

    Contract: a one sided 95 percent upper limit on the rate when the clusters are independent,
    in the worst case that every sample of a cluster with an event is an event. It is 3k/G at
    zero events, which is 3/P for P clusters of equal n, and it does not fall as event_clusters
    grows."""
    if event_clusters < 0 or largest <= 0 or total < largest:
        raise ValueError(
            f"cluster_bound needs event_clusters >= 0 and 0 < largest <= total, got "
            f"{event_clusters}, {largest} and {total}"
        )
    factor = ZERO_EVENT_FACTOR if event_clusters == 0 else poisson_upper(event_clusters)
    return min(1.0, factor * largest / total)


def sparse_limits(factors: Iterable[Factor], total: int) -> tuple[float, float] | None:
    """(low, high) of the sparse bound of a rate of n total over its resampled factors, or None
    when no factor is sparse. A factor whose events sit in 0 < hit_clusters < MIN_EVENT_CLUSTERS
    clusters gives high, the largest cluster_bound over such factors, with low 0. A factor whose
    samples that are not events sit in 0 < miss_clusters < MIN_EVENT_CLUSTERS clusters gives the
    mirror, low 1 minus the largest such bound, with high 1. When both kinds occur, both limits
    are kept."""
    found = list(factors)
    hits = [
        cluster_bound(f.hit_clusters, f.largest, total)
        for f in found
        if 0 < f.hit_clusters < MIN_EVENT_CLUSTERS
    ]
    misses = [
        cluster_bound(f.miss_clusters, f.largest, total)
        for f in found
        if 0 < f.miss_clusters < MIN_EVENT_CLUSTERS
    ]
    if not hits and not misses:
        return None
    return (1.0 - max(misses) if misses else 0.0, max(hits) if hits else 1.0)
