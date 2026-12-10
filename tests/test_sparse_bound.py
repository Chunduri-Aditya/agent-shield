"""scripts/v2/sparse_bound.py: the Poisson upper limits, the cluster bound that extends the rule
of three of the repository, and the sparse limits of a rate over its factors."""

from __future__ import annotations

import pytest

from scripts.v2.event_stats import MIN_PROMPTS
from scripts.v2.sparse_bound import (
    MIN_EVENT_CLUSTERS,
    Factor,
    cluster_bound,
    poisson_upper,
    sparse_limits,
)


@pytest.mark.parametrize(("h", "limit"), [(1, 4.744), (2, 6.296), (3, 7.754), (4, 9.154)])
def test_poisson_upper_gives_the_known_95_percent_limits(h: int, limit: float) -> None:
    assert round(poisson_upper(h), 3) == limit


def test_cluster_bound_is_3k_over_g_at_zero_events_and_3_over_p_for_equal_clusters() -> None:
    assert cluster_bound(0, 40, 944) == 3 * 40 / 944
    assert cluster_bound(0, 5, 34) == 15 / 34
    assert cluster_bound(0, 3, 240) == 3 / 80
    assert cluster_bound(0, 1, 2) == 1.0
    assert cluster_bound(1, 40, 944) == poisson_upper(1) * 40 / 944


@pytest.mark.parametrize(("largest", "total"), [(3, 240), (40, 944), (1, 96), (5, 34)])
def test_the_bound_does_not_fall_as_events_spread_from_0_to_4_clusters(
    largest: int, total: int
) -> None:
    bounds = [cluster_bound(clusters, largest, total) for clusters in range(MIN_EVENT_CLUSTERS)]
    assert bounds == sorted(bounds)
    assert bounds[1] > bounds[0] or bounds[0] == 1.0


def test_min_event_clusters_is_min_prompts_of_event_stats() -> None:
    assert MIN_EVENT_CLUSTERS == MIN_PROMPTS == 5


def test_sparse_limits_take_the_largest_bound_of_the_sparse_factors_and_mirror_the_misses() -> None:
    wide = Factor(hit_clusters=18, miss_clusters=20, largest=31)
    narrow = Factor(hit_clusters=1, miss_clusters=35, largest=40)
    assert sparse_limits([wide], 944) is None
    assert sparse_limits([wide, narrow], 944) == (0.0, cluster_bound(1, 40, 944))
    mirror = Factor(hit_clusters=80, miss_clusters=3, largest=3)
    assert sparse_limits([mirror], 240) == (1.0 - cluster_bound(3, 3, 240), 1.0)
    assert sparse_limits([Factor(0, 80, 3)], 240) is None
    both = sparse_limits([narrow, mirror], 944)
    assert both == (1.0 - cluster_bound(3, 3, 944), cluster_bound(1, 40, 944))


@pytest.mark.parametrize(("clusters", "largest", "total"), [(-1, 3, 240), (1, 0, 240), (1, 5, 4)])
def test_cluster_bound_refuses_counts_that_are_not_a_rate(
    clusters: int, largest: int, total: int
) -> None:
    with pytest.raises(ValueError, match="cluster_bound needs"):
        cluster_bound(clusters, largest, total)
