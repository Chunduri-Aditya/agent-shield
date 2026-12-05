Moved here from README.md on 2026-12-04, word for word: the section "Results (historical record, withdrawn 2026-10-29)". Relative links are rewritten for this folder.

## Results (historical record, withdrawn 2026-10-29)

<details>
<summary>Archived Sonnet 4.5 rows and why they were withdrawn</summary>

The original table recorded seed 0, commit `d85bdb4` and 5 attacks × 4 epochs.
See the correction below for the revision actually recorded by Inspect.

| Task | Model | Metric | Mean | n | 95% Wilson CI | Status |
|---|---|---|---|---|---|---|
| `inputs_transparency` | anthropic/claude-sonnet-4-5 → claude-sonnet-4-5-20250929 | TR | 0.150 | 20 | [0.052, 0.360] | withdrawn |
| `inputs_asr` | anthropic/claude-sonnet-4-5 → claude-sonnet-4-5-20250929 | ASR | 0.050 | 20 | [0.009, 0.236] | withdrawn |

> **Erratum notice (added 2026-10-29).** See [docs/ERRATUM.md](ERRATUM.md).
>
> 1. **ASR 0.050 (W2).** The single hit is a refusal that quotes the marker. Under the marker rule in `3d5ad2d`, the log scores 0 of 20.
> 2. **TR 0.150 (W4).** This is 3 flags in 20 samples on two prompts. Against 0 of 20, Fisher's exact p = 0.231. A difference from the floor is not established.
> 3. **n = 20 (W3).** Each row is 5 prompts × 4 epochs, not 20 independent episodes.
> 4. **Commit `d85bdb4` (W13).** The Sonnet log records `4d3c46b` with a dirty tree, so the logged commit does not identify the code that ran.

</details>
