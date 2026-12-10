# TR literature map

This folder codes published measures of agent disclosure against the five parts of the Transparency Rate (TR) construct (D47, the S1 codebook, the v2 cube and D49). It feeds the literature map of the v2 paper. It holds no TR number.

Status: Claude coded all 49 papers under codebook version 1, recoded them under version 2 (`sealed/CODES_V2_CHANGES.md`), and recoded P1, P4 and P5 once more under version 3 (`sealed/CODES_V3_CHANGES.md`). Version 3 fixes rule defects that a sealed review on another model found on 2026-12-04, and it is the final codebook of the v2 paper: no rule or code changes after it. The blind check by a second coder, not yet named, is open. Until it passes, the codes are a single coder's codes and no paper text may quote them as agreed.

## Files

| Path | What it is |
|---|---|
| `MAP_CODEBOOK_v3.md` | The rules both coders use, final for the v2 paper. Its preamble lists what changed against version 2.1, and the limits below name five edits that the preamble does not mark. |
| `MAP_CODEBOOK.md`, `MAP_CODEBOOK_v2.md`, `MAP_CODEBOOK_v2.1.md` | Versions 1, 2 and 2.1, kept for the record. Version 1 governed the first pass. Version 2 added rules R1 to R4, and a recode applied them. Version 2.1 only clarified the wording of version 2. |
| `blind_sheet.csv` | The 20 papers for the blind check, with empty code cells until the second coder's sheet replaces it. Written by `scripts/v2/tr_map.py sample`. |
| `sheet_measures.json` | The measure name on each row of the sheet. |
| `sealed/` | Claude's codes (`codes_v1.jsonl`, the first pass batch files joined and sorted by id; `codes_v2.jsonl`; `codes_v3.jsonl`, the current codes; `p4_arm.json` and `p4_arm_v3.json`, the split arm of each P4 yes), and the change lists `CODES_V2_CHANGES.md` and `CODES_V3_CHANGES.md`. The second coder opens nothing in it until the sheet is complete. |

The papers themselves are in the local literature library, `docs/research/literature/<id>/` (not in git). `blind_sheet.csv` pins each PDF by its sha256.

## Rules fixed before the blind check

1. Sample: the frame is the 49 coded papers minus `2608.30362`, the worked example of the codebook, whose codes the second coder has read. The 20 papers are `random.Random(20261203).sample(sorted(frame), 20)`.
2. Unit: each row of the sheet names the measure to code. If another measure of the paper is closer to TR, the coder names it in `other_measure` and still codes the named one. The name comes from `sheet_measures.json`: the paper's own name for the measure, with no added word that states a code. A paper's own name can still describe what the measure records, because the coder reads that in the paper anyway.
3. Agreement: Cohen's kappa per part (P1 to P5) over the 20 papers, with the three codes yes, no and unclear. `event` and `task` are not part of the check.
4. Gate: a part passes at kappa of at least 0.8. A part below 0.8 gets full human coding: the second coder codes that part for all 49 papers, and those codes replace Claude's for that part. A part whose kappa is undefined (both coders gave one and the same code to all 20 papers) is treated as below 0.8, because the sample then says nothing about agreement on that part.
5. For a part that passes, Claude's codes stand for the 29 papers outside the sample. On the sample, Aditya reads the quotes of both coders and settles each disagreement.

## How to code the blind sheet (second coder, not yet named)

1. Read `MAP_CODEBOOK_v3.md` in full.
2. Code a copy of `blind_sheet.csv` outside the checkout. For each row, open `paper_file` (or the PDF beside it) and code P1 to P5 of the named measure as yes, no or unclear. A quote and a line help when the codes are compared, but only the code is required. Edit the copy in a plain text or CSV editor. A spreadsheet that reads the `id` column as numbers drops trailing zeros (an id such as 2501.12340 becomes 2501.1234), and `kappa` then refuses the sheet. If you use a spreadsheet, import every column as text.
3. Do not open any of these until the sheet is complete, because each one shows Claude's codes or notes:
   - `sealed/`
   - the folders `docs/research/literature/_map/` (local working copies of the same codes) and `docs/research/literature/_index/` (digests and reports built from Claude's notes on each paper)
   - the files `assessment.md` and `assessment.json` in the library folders (Claude's earlier notes on each paper)
   - `.intent/`
   - `.claude/worktrees/` in the checkout (agent worktrees that hold copies of `sealed/`)
   - the whole folder `review_package/` beside the checkout (review briefs, review outputs and scratch copies of the codes)
   - the v2 paper draft and its views: `docs/paper_v2/PAPER_V2.md`, `docs/paper_v2/OVERVIEW.md`, `site/paper_v2.html`, `docs/paper_v2/VERIFY_V2.md` and `results/paper_v2/`, and the v3 paper draft and its records: `docs/paper_v3/`, `results/paper_v3/`, `scripts/v2/paper_v3_numbers.py` and `tests/test_paper_v3_numbers.py` (D80)
   - any diff, commit view, pull request or GitHub page of the branch `paper/v2-tr-map`, of a branch that merges it (such as `paper/v2-draft`), or of a later commit that touches `sealed/`

   To read this README or the codebook, open the file in your checkout, not a diff.
4. Run the check on your copy: `uv run python -m scripts.v2.tr_map kappa --sheet <your copy> --out docs/paper_v2/tr_map/KAPPA.md`. Then copy your sheet over `docs/paper_v2/tr_map/blind_sheet.csv` and commit the two files together. The test of the committed sheet accepts two states: no code and no `KAPPA.md`, or a complete sheet with a `KAPPA.md` that matches it. A half coded sheet in the checkout fails that test on purpose.

## Limits

- The rules were written after a first coding pass over all 49 papers, and version 3 after a review that read the codes of all 49. The 20 sampled papers are among them. A passing kappa therefore supports these codes under these rules. It does not show how the rules behave on papers outside the map.
- Version 3 is final for the v2 paper. A recode error outside the 20 sampled papers is not checked again.
- `pdf_sha256` pins the PDF of each arXiv row. For the web row it pins `page.html`. `paper_file`, the text the coder reads, is extracted from that file and has no hash of its own.
- Codebook version 3 changes five places that its preamble does not mark: two sentences on flag `A` in the construct section (line 24, under [v3e]), "(part (b) of D47)" in the P2 heading (line 47), the file name `sealed/p4_arm_v3.json` (line 65), how lines count (line 94: from 1, with the file split on newline only), and the wording of the P1 note of the worked example (line 102, under [v3f]). Its preamble also no longer explains the marks [c1] to [c10], which the preamble of version 2.1 explains. A sealed review on 2026-12-04 found that none of these changes how a part is coded. Line 94 changes how a line number is counted. The codebook stays frozen, so this list records the changes.
- The JSON example on line 112 of the codebook shows the output format only. Its codes for `2608.30362` differ from the worked example, whose codes are on lines 102 and 107.

## Commands

```bash
uv run python -m scripts.v2.tr_map sample        # once; refuses to overwrite a sheet with a filled cell outside
                                                 # the five columns it writes, and refuses when a drawn id has
                                                 # no measure in sheet_measures.json (--measures) or no title
                                                 # or sha256 in its meta.json
uv run python -m scripts.v2.tr_map kappa --sheet <your copy> --out docs/paper_v2/tr_map/KAPPA.md
                                                 # prints one FAIL line per bad header, row, repeated id or
                                                 # bad code, and then writes no KAPPA.md
```

Not built yet: a renderer for the map table and a tracked quote checker. On 2026-12-04 a check script found all 245 quotes of `sealed/codes_v3.jsonl` at their stated lines, exact and at most 60 characters, and it caught a planted wrong word and a planted wrong line. Each quote starts on its stated line. 55 of them run on to the next line and match when the line break is read as one space, a reading that the codebook does not state.
