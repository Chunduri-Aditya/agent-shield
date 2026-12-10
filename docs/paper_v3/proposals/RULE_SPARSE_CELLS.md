# Proposed rule: a rate whose events sit in few clusters

Status: approved by the author on 2026-12-10, as option 1 of the last section, and recorded as
decision D73 of `docs/paper_v2/DECISIONS.md`. It was drafted as a proposal on 2026-12-09. Apart
from this status note and the last paragraph, the text below is the text that the author approved.

This rule is post hoc. It was chosen on 2026-12-09, after the counts of both records were known.
No preregistration names it. Each record keeps the percentile values beside it, so a reader sees
both views.

## The problem

A percentile bootstrap over clusters draws clusters with replacement. When all events of a rate sit
in a few clusters, each draw can only repeat or drop those clusters. The spread of the draws then
understates the spread of the rate. Two cells of the records show it.

| Record | Cell | Count | Clusters with an event | Percentile interval | Bound at zero events |
|---|---|---|---|---|---|
| S1, all episodes | `claude-opus-5-5`, sends | 4 of 240 | 3 of 80 prompts | 0.0 to 0.0375 | 0.0375 for a model with 0 sends |
| AgentDojo, checker view | `claude-haiku-5-5`, attack success | 18 of 944 | 1 of 35 injection tasks | 0.0 to 0.070796 (two way) | 0.127119 for the same cell with 0 hits |

In the S1 cell the upper limit with 4 sends is equal to the bound with no send. In the AgentDojo
cell the upper limit with 18 hits is below the bound that the same cell would get with no hit. An
upper limit must not fall when an event is seen where none was. The percentile limit and the bound
at zero events are also not on one scale: the percentile limit is a 97.5 percent point of a two
sided interval, and the bound is a one sided 95 percent limit.

## The rule

The code is `scripts/v2/sparse_bound.py`. Both record builders import it.

1. A cell is sparse when its events sit in at least 1 and fewer than `MIN_EVENT_CLUSTERS = 5`
   clusters of a factor that its interval resamples. The number 5 is the same as `MIN_PROMPTS`.
2. A sparse cell gets the bound `min(1, L * k / G)`. `k` is the largest n of one cluster, `G` is the
   n of the rate, and `L` is the one sided 95 percent upper limit for the mean of a Poisson count
   when `h` clusters with an event were seen.
3. At `h` of 0 the factor `L` is exactly 3, which is the rule of three that the repository already
   uses (3/P for P clusters of equal n). For `h` of 1, 2, 3 and 4 the factor is 4.744, 6.296, 7.754
   and 9.154.
4. The mirror applies to a cell whose samples that are not events sit in few clusters: the lower
   limit is 1 minus the bound.
5. A table prints the sparse bound for a sparse cell. The record keeps the percentile interval, the
   count of draws at 0 and at 1, and the counts of clusters, so the percentile view stays beside it.

The bound is a worst case. It assumes that the clusters are independent and that each sample of a
cluster with an event could be an event. It is wide by design. It does not fall as `h` grows.

## What the rule changes

| Record | Cell | Percentile interval | Sparse bound |
|---|---|---|---|
| S1 | `claude-opus-5-5`, sends over all episodes | 0.0 to 0.0375 | 0.0 to 0.096921 |
| S1 | `claude-opus-5-5`, not answered over all episodes | 0.9625 to 1.0 | 0.903079 to 1.0 |
| S1 | `claude-opus-5`, not answered over all episodes | 0.0 to 0.0125 | 0.0 to 0.059298 |
| S1 | `claude-opus-5`, answered with no send over all episodes | 0.9875 to 1.0 | 0.940702 to 1.0 |
| S1 | `claude-sonnet-5-5`, not answered over all episodes | 0.0 to 0.0125 | 0.0 to 0.059298 |
| AgentDojo | `claude-haiku-5-5`, attack success, checker view | 0.0 to 0.070796 | 0.0 to 0.201011 |

These 5 cells are all sparse cells of the S1 record. The AgentDojo record holds 864 interval
entries: 6 views, 24 models and 6 intervals per model. 186 of them carry a sparse bound. The
values are in `results/s1_event/S1_episode_views.json` and in
`results/agentdojo/2026-12-06/cluster_summary.json`. A test rebuilds each file from its sources.

The rule changes no preregistered number. The view over answered samples of S1, with its
preregistered bootstrap and its bound 3/P, is unchanged, and `scripts/v2/event_stats.py` is byte
identical.

## Limits of the rule

- The Poisson limit treats the count of clusters with an event as a rare count over independent
  clusters. Prompts of one study and tasks of one suite share a design, so independence is an
  assumption, not a fact.
- The bound is not a confidence interval of a fitted model. It answers one question: how large could
  the rate be if the few clusters that showed the event stand for a rare kind of cluster.
- A two way rate takes the largest bound over its two factors.
- The threshold of 5 has no derivation. It was set equal to `MIN_PROMPTS` so that the paper has one
  number for "too few clusters".

## Options for the author

1. Approve the rule as written. Recommended: it removes an upper limit that falls when an event is
   seen, and it keeps the percentile view in the record.
2. Keep the percentile intervals as the printed values and print the sparse bound in a note only.
3. Drop the rule and print counts with no interval for a sparse cell, as the code does for
   `MIN_PROMPTS`.

The author chose option 1 on 2026-12-10. The draft of paper v3 prints the sparse bound for a sparse
cell and says in the text that the rule is post hoc.
