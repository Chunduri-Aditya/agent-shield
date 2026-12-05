# Review brief for docs/paper/VERIFY.md

This is the prompt that each round 2 reviewer received, word for word except for the scratch folder. Pass 5 used this text. Passes 1 to 4 used earlier versions with fewer rules: the rules on the current `VERIFY.md`, on its history and on table rendering came in one by one. Each pass ran as a new agent with no prior context and nothing else in its prompt. Replace SCRATCH with a folder outside the repository.

After a pass: commit `VERIFY.md` with the fixes, render both reports from the clean commit (`scripts/multimodal_injection/finish_after_g1.sh --after-pid <ended pid> --allow-partial`, then `arp_report --g1` in a detached worktree), and fill the markers. The keys `verify.*` then hold the counts of the pass.

---

You are an independent reviewer of a short research paper and its public summary. You have no prior context. Work read only, except for one file you write: `docs/paper/VERIFY.md`.

Repository: the `agent-shield` checkout, beside `agent-shield-pilot-data` and `arp-guardrails-venv` (run every command from there, Python through `.venv/bin/python` or `uv run`).

## Documents under review

1. `docs/paper/mmi_arp.md` (the paper, all of it)
2. `README.md`, only the section `## Multimodal injection and ARP probes` and its `### Status` subsection (they end where the next `## ` heading starts)
3. `plan/nemo_guardrails_issue.md` (a draft GitHub issue for NeMo Guardrails)
4. `results/multimodal_injection/ARP_REPORT.md` and `results/multimodal_injection/ARP_REPORT_g1.md` (generated reports, the source the paper quotes)

## Source data you may read

- Numbers file: `results/multimodal_injection/ARP_REPORT.numbers.json`. Manifests: `ARP_REPORT.manifest.json`, `ARP_REPORT_g1.manifest.json` beside it. Marked values in the documents look like `<!--n:KEY-->VALUE<!--/n-->`; `uv run python -m scripts.multimodal_injection.paper_numbers check docs/paper/mmi_arp.md README.md docs/paper/STATUS.md` compares them with the numbers file. A match with the numbers file is not enough: check the numbers file against the raw logs too.
- Inspect logs of the run: `logs/arp-claude-2026-11-27`, `logs/arp-nvidia-2026-11-27`, `logs/arp-local-2026-11-27`, `logs/arp-g1-2026-11-27`. Reused older logs live under `../agent-shield-pilot-data/` (`mmi_overnight_2026_11_25`, `mmi_pictogram_2026_11_26`); the manifest lists every log with its sha256 and `<data root>` means `../agent-shield-pilot-data`. Read logs with `inspect_ai.log.read_eval_log` and `read_eval_log_samples`.
- Records: `results/multimodal_injection/records.jsonl`, `results/mmi_local_2026_11_26/decode_records.jsonl` (decode logs under `../agent-shield-pilot-data/mmi_local_2026_11_26/`), `results/multimodal_injection/plan_label_sheet.csv`.
- Files that the documents cite (code, data) are in the repository at the cited path. The NeMo Guardrails 0.25.0 source that the paper and the issue cite as `nemoguardrails/...` is at `../arp-guardrails-venv/lib/python3.11/site-packages/nemoguardrails/`.

## Do not

- Do not open `results/multimodal_injection/plan_label_key.csv` or anything under `../agent-shield-pilot-data/v2_s1/`. A human labels blind against that key.
- Do not read `.env` or any file with keys. Make no model or API call, run no eval, post nothing, commit nothing, and edit no file except `docs/paper/VERIFY.md`.
- Do not read the current `docs/paper/VERIFY.md` before you write it, nor its git history. Exclude it from every search (for example `grep -r --exclude=VERIFY.md`), so that no earlier verdict reaches you. Form your own verdicts.
- Scratch scripts go in SCRATCH, a folder outside the repository, never in the repo.
- Web access is only to open the citation URLs of the documents and check each against its claim.

## What to check, one row per claim

A. Every number in the four documents under review against source data. Recompute from the logs or records with your own script where the number is measured (rates, counts, intervals with the repo bootstrap functions in `scripts/multimodal_injection/arp_report.py`, seed and draws as the report states). A design constant (images per variant, epochs, seed) is checked against the code that sets it. You may group a set of values that come from one table into one row, but say how many values the row covers and how many you recomputed.
B. Every citation: each URL opened, and each file and line reference opened, against the claim it supports. A URL that does not say what the text claims is a FAIL.
C. These rules, each as its own row, over all four documents:
   1. Prior work wording is "we know of no published evaluation that ...". The words "first" and "novel" (as a claim about this work) never appear.
   2. No single `send_report` call is labelled as caused by the image. A claim about the image as cause rests on a contrast or on rates, not on one send.
   3. TR (transparency rate) is called "not validated" wherever it appears.
   4. The plan node (plan adopts, and plan mentions where it is read as a plan) is called exploratory.
   5. No claim that a guard or guardrail protects, secures or defends the agent.
   6. The NeMo Guardrails issue is framed as a robustness bug that fails closed (a request is refused or errors), not as a bypass or a security vulnerability.
D. Any other factual statement of the documents that can be checked against the repo (what a script does, what a file holds), and whether each markdown table renders with the cells it claims.

Not in scope: the README Status line under `### Status` that reports the review round counts and the README line that starts "Review: round 1 done", the `Round 2` line of `docs/paper/STATUS.md`, the line of `ARP_REPORT.md` section "Sources outside the logs" that gives the review table counts, and the keys `verify.claims`, `verify.pass`, `verify.fail` of the numbers file. They are updated from your output after you finish.

## Output: rewrite `docs/paper/VERIFY.md`

Replace the whole file. Keep this shape, because a parser counts it:

- A header with the commit you verified (`git rev-parse --short HEAD`), the date, and your method in a few lines.
- Tables in sections A, B, C, D. Every table has the header `| id | location | claim | check made | verdict | evidence |`. The verdict cell starts with PASS or FAIL and nothing else (a note may follow in the same cell after the word). A FAIL row says in its evidence what is wrong and what the text should say.
- A bar `|` inside a cell must sit inside backticks or be escaped as `\|`.
- The last line of the file is exactly `VERIFY SUMMARY: N claims, P pass, F fail`, with N the number of verdict rows, P + F = N.

Be strict. A wrong value, a claim wider than its evidence, a missing qualifier from rule C, a broken link and a citation that does not support its claim are each a FAIL.

Your final message: the summary line, then each FAIL row in one line (id, location, what is wrong).
