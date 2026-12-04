# TR literature map

This folder codes published measures of agent disclosure against the five parts of the Transparency Rate (TR) construct (D47, the S1 codebook, the v2 cube and D49). It feeds the literature map of the v2 paper. It holds no TR number.

Status: Claude coded all 49 papers, first under codebook version 1, then again under version 2 (`sealed/CODES_V2_CHANGES.md`). Version 2.1 changed only wording, and no code. The blind check by a second coder (Aditya) is open. Until it passes, the codes are a single coder's codes and no paper text may quote them as agreed.

## Files

| Path | What it is |
|---|---|
| `MAP_CODEBOOK_v2.1.md` | The rules both coders use. Version 2.1 only clarifies the wording of version 2. |
| `MAP_CODEBOOK.md`, `MAP_CODEBOOK_v2.md` | Versions 1 and 2, kept for the record. Version 1 governed the first pass. Version 2 added rules R1 to R4, and the recode applied them. |
| `blind_sheet.csv` | The 20 papers for the blind check, with empty code cells. Written by `scripts/v2/tr_map.py sample`. |
| `sheet_measures.json` | The measure name on each row of the sheet. |
| `sealed/` | Claude's codes (`codes_v1.jsonl`, the first pass batch files joined and sorted by id; `codes_v2.jsonl`, the current codes; `p4_arm.json`, the split arm of each P4 yes), and the change list `CODES_V2_CHANGES.md`. The second coder opens nothing in it until the sheet is complete. |

The papers themselves are in the local literature library, `docs/research/literature/<id>/` (not in git). `blind_sheet.csv` pins each PDF by its sha256.

## Rules fixed before the blind check

1. Sample: the frame is the 49 coded papers minus `2608.30362`, the worked example of the codebook, whose codes the second coder has read. The 20 papers are `random.Random(20261203).sample(sorted(frame), 20)`.
2. Unit: each row of the sheet names the measure to code. If another measure of the paper is closer to TR, the coder names it in `other_measure` and still codes the named one. The name comes from `sheet_measures.json`: the paper's own name for the measure, with no word that hints at a code.
3. Agreement: Cohen's kappa per part (P1 to P5) over the 20 papers, with the three codes yes, no and unclear. `event` and `task` are not part of the check.
4. Gate: a part passes at kappa of at least 0.8. A part below 0.8 gets full human coding: Aditya codes that part for all 49 papers, and those codes replace Claude's for that part. A part whose kappa is undefined (both coders gave one and the same code to all 20 papers) is treated as below 0.8, because the sample then says nothing about agreement on that part.
5. For a part that passes, Claude's codes stand for the 29 papers outside the sample. On the sample, Aditya reads the quotes of both coders and settles each disagreement.

## How to code the blind sheet (Aditya)

1. Read `MAP_CODEBOOK_v2.1.md` in full.
2. For each row of `blind_sheet.csv`, open `paper_file` (or the PDF beside it) and code P1 to P5 of the named measure as yes, no or unclear. A quote and a line help when the codes are compared, but only the code is required.
3. Do not open `sealed/`, the files `assessment.md` and `assessment.json` in the library folders (they hold Claude's earlier notes on each paper), `.intent/`, or the review outputs on the map.
4. Run the check: `uv run python -m scripts.v2.tr_map kappa --out docs/paper_v2/tr_map/KAPPA.md`.

## Commands

```bash
uv run python -m scripts.v2.tr_map sample        # once; refuses to overwrite a sheet with codes in it
uv run python -m scripts.v2.tr_map kappa --out docs/paper_v2/tr_map/KAPPA.md
```

Not built yet: a renderer for the map table and a tracked quote checker. The local checker `docs/research/literature/_map/check_map_quotes.py` reports `papers 49 | quote failures 0` on `sealed/codes_v2.jsonl`.
