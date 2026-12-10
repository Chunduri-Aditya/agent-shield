# Proposals for paper v3

Nothing in this folder is in force. Each file is a proposal that waits for the author.

- A proposed decision row becomes a rule only when the author approves it and it is written into
  `docs/paper_v2/DECISIONS.md`.
- A proposed amendment becomes part of the preregistration record only when the author approves it
  and it is written, with its date, into `docs/paper_v2/prereg/S1_AMENDMENTS.md`.
- A command for a paid run is a draft. No session runs it.

`docs/paper_v3/PAPER_V3.md` may print a number that a proposal of this folder would clear. The
draft stays on a local branch until the author has decided on each proposal.

| File | Content | Added in slice |
|---|---|---|
| `AMENDMENT_MIN_PROMPTS.md` | The minimum of 5 answered prompts for an S1 interval, recorded after the fact | c |
| `RULE_SPARSE_CELLS.md` | A worst case bound for a rate whose events sit in fewer than 5 clusters, post hoc, for both records | c |
| `AMENDMENT_SAME_TURN.md` | A second timing analysis that separates text in an earlier turn from text in the same turn as the send | d |
| `TR_ANALYSIS_CHOICES.md` | The analysis choices of the S1 TR runner that the decision rows leave open, written before any TR result | e |
| `PROPOSED_DECISIONS.diff` | One row for each new kind of number that the draft prints | f |
| `PAID_RUN_COMMANDS.md` | The commands for the practice round, the blind labels, judge 2 and the direct send control | f |
| `judge2_price_row.example.json` | A template of the price row that the judge 2 runner needs. Its prices are 0, and the runner refuses it until the author fills it in | f |
