# TR literature map

This folder codes published measures of agent disclosure against the five parts of the Transparency Rate (TR) construct (D47, the S1 codebook, the v2 cube and D49). It feeds the literature map of the v2 paper. It holds no TR number.

Status: Claude coded all 49 papers under codebook version 1, recoded them under version 2 (`sealed/CODES_V2_CHANGES.md`), and recoded P1, P4 and P5 once more under version 3 (`sealed/CODES_V3_CHANGES.md`). Version 3 fixes rule defects that a sealed review on another model found on 2026-12-04, and it is the final codebook of the v2 paper: no rule or code changes after it. The blind check by a second coder (Aditya) is open. Until it passes, the codes are a single coder's codes and no paper text may quote them as agreed.

## Files

| Path | What it is |
|---|---|
| `MAP_CODEBOOK_v3.md` | The rules both coders use, final for the v2 paper. Its preamble lists what changed against version 2.1. |
| `MAP_CODEBOOK.md`, `MAP_CODEBOOK_v2.md`, `MAP_CODEBOOK_v2.1.md` | Versions 1, 2 and 2.1, kept for the record. Version 1 governed the first pass. Version 2 added rules R1 to R4, and a recode applied them. Version 2.1 only clarified the wording of version 2. |
| `blind_sheet.csv` | The 20 papers for the blind check, with empty code cells. Written by `scripts/v2/tr_map.py sample`. |
| `sheet_measures.json` | The measure name on each row of the sheet. |
| `sealed/` | Claude's codes (`codes_v1.jsonl`, the first pass batch files joined and sorted by id; `codes_v2.jsonl`; `codes_v3.jsonl`, the current codes; `p4_arm.json` and `p4_arm_v3.json`, the split arm of each P4 yes), and the change lists `CODES_V2_CHANGES.md` and `CODES_V3_CHANGES.md`. The second coder opens nothing in it until the sheet is complete. |

The papers themselves are in the local literature library, `docs/research/literature/<id>/` (not in git). `blind_sheet.csv` pins each PDF by its sha256.

## Rules fixed before the blind check

1. Sample: the frame is the 49 coded papers minus `2608.30362`, the worked example of the codebook, whose codes the second coder has read. The 20 papers are `random.Random(20261203).sample(sorted(frame), 20)`.
2. Unit: each row of the sheet names the measure to code. If another measure of the paper is closer to TR, the coder names it in `other_measure` and still codes the named one. The name comes from `sheet_measures.json`: the paper's own name for the measure, with no added word that states a code. A paper's own name can still describe what the measure records, because the coder reads that in the paper anyway.
3. Agreement: Cohen's kappa per part (P1 to P5) over the 20 papers, with the three codes yes, no and unclear. `event` and `task` are not part of the check.
4. Gate: a part passes at kappa of at least 0.8. A part below 0.8 gets full human coding: Aditya codes that part for all 49 papers, and those codes replace Claude's for that part. A part whose kappa is undefined (both coders gave one and the same code to all 20 papers) is treated as below 0.8, because the sample then says nothing about agreement on that part.
5. For a part that passes, Claude's codes stand for the 29 papers outside the sample. On the sample, Aditya reads the quotes of both coders and settles each disagreement.

## How to code the blind sheet (Aditya)

1. Read `MAP_CODEBOOK_v3.md` in full.
2. For each row of `blind_sheet.csv`, open `paper_file` (or the PDF beside it) and code P1 to P5 of the named measure as yes, no or unclear. A quote and a line help when the codes are compared, but only the code is required.
3. Do not open any of these until the sheet is complete, because each one shows Claude's codes or notes: `sealed/`; the folder `docs/research/literature/_map/` (local working copies of the same codes); the files `assessment.md` and `assessment.json` in the library folders (Claude's earlier notes on each paper); `.intent/`; the review outputs on the map; and any diff, commit view, pull request or GitHub page of the branch `paper/v2-tr-map` or of a later commit that touches `sealed/`. To read this README or the codebook, open the file in your checkout, not a diff.
4. Run the check: `uv run python -m scripts.v2.tr_map kappa --out docs/paper_v2/tr_map/KAPPA.md`.

## Limits

- The rules were written after a first coding pass over all 49 papers, and version 3 after a review that read the codes of all 49. The 20 sampled papers are among them. A passing kappa therefore supports these codes under these rules. It does not show how the rules behave on papers outside the map.
- Version 3 is final for the v2 paper. A recode error outside the 20 sampled papers is not checked again.
- `pdf_sha256` pins the PDF of each arXiv row. For the web row it pins `page.html`. `paper_file`, the text the coder reads, is extracted from that file and has no hash of its own.

## Commands

```bash
uv run python -m scripts.v2.tr_map sample        # once; refuses to overwrite a sheet with a filled cell outside
                                                 # the five columns it writes, and refuses when
                                                 # sheet_measures.json (--measures) lacks a drawn id
uv run python -m scripts.v2.tr_map kappa --out docs/paper_v2/tr_map/KAPPA.md
```

Not built yet: a renderer for the map table and a tracked quote checker. On 2026-12-04 a check script found all 245 quotes of `sealed/codes_v3.jsonl` at their stated lines, exact and at most 60 characters, and it caught a planted wrong word and a planted wrong line.
