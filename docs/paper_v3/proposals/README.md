# Proposals for paper v3, as decided

The author decided the proposals of this folder on 2026-12-10. The files stay here because the
decision rows and the amendments cite them.

- The decision rows are D70 to D80 of `docs/paper_v2/DECISIONS.md`. Row D79 records that the
  draft prints no count of held out labels.
- The amendments are A4, A5 and A6 of `docs/paper_v2/prereg/S1_AMENDMENTS.md`, which pins the
  file that holds the text of each by its sha256.
- The paid run commands stay commands for the author's terminal. No session runs them, and each
  paid run needs the author's own word.

| File | Content | State |
|---|---|---|
| `AMENDMENT_MIN_PROMPTS.md` | The minimum of 5 answered prompts for an S1 interval, recorded after the fact | amendment A4, decision D72 |
| `RULE_SPARSE_CELLS.md` | A worst case bound for a rate whose events sit in fewer than 5 clusters, post hoc, for both records | decision D73, option 1 |
| `AMENDMENT_SAME_TURN.md` | A second timing analysis that separates text in an earlier turn from text in the same turn as the send | amendment A5, decision D75 |
| `TR_ANALYSIS_CHOICES.md` | The analysis choices of the S1 TR runner, written before any validated TR result | in force, decision D77 and amendment A6 |
| `PAID_RUN_COMMANDS.md` | The commands for the practice round, the blind labels, judge 2 and the direct send control | design of the direct send control and cost caps of both paid runs in decision D78, and no run without the author's word |
| `judge2_price_row.example.json` | A template of the price row that the judge 2 runner needs. Its prices are 0, and the runner refuses it until the author fills it in | unchanged |

The file `PROPOSED_DECISIONS.diff` held the rows as proposals. It was removed when the rows were
written into `docs/paper_v2/DECISIONS.md`, and the git history keeps it.
