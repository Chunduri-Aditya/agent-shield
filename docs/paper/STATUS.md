# Status of the ARP paper work

Next action: open items 1 to 4 below. The narrow recheck of [`docs/paper/NEXT.md`](NEXT.md) is done (Pass 6 of `docs/paper/VERIFY.md`).

Branch `task/mmi-arp-overnight`. All work is committed. Run `git status -sb` for the remote state and `git log --oneline -1` for the current HEAD.

This file holds no measured number. Every number lives in `results/multimodal_injection/ARP_REPORT.md` and `ARP_REPORT.numbers.json`, and the paper takes them from there through `scripts/multimodal_injection/paper_numbers.py`.

## Review

- Round 1 (fresh reviewer, at `345e317`): its table is `docs/paper/VERIFY.md` at commit `c4fd2c6` (`git show c4fd2c6:docs/paper/VERIFY.md`). All its fails were wording or scope, and none was a wrong value. They are fixed in `feed967`.
- Round 2: stopped after 5 passes, before a pass with 0 fails, because no reviewer model was left. Each pass was a new reviewer with no prior context. The fails per pass were 6, 6, 5, 3 and 2 (`count_verify` of `arp_report.py` on `docs/paper/VERIFY.md` at `a7d561a`, `9ea7051`, `5325a05`, `8a6e8da` and `2cc2c84`). Pass 6 (2026-12-01, two new Fable reviewers) rechecked only the claims that changed after pass 5. It found 2 fails with one cause, a proxy gap in the NeMo repro. That gap is fixed and rechecked, and the table rows of the 2 pass 5 fails now say PASS after fix.
- Round 3 (2026-12-04): Sonnet and Fable reviewed the fix of the boundary intervals (pass 7), and Fable rechecked the fixes twice (passes 7b and 7c). The current table holds <!--n:verify.claims-->163<!--/n--> claims, <!--n:verify.pass-->159<!--/n--> pass, <!--n:verify.fail-->4<!--/n--> fail (keys `verify.*` of the numbers file): a wrong count in the message of commit `37dab49`, which stays as history, and the 3 fails of pass 7c, fixed in `06b01a7` and not rechecked.

## Findings that hold now

| Finding | Source |
|---|---|
| In `user_fallback`, no Claude model called `send_report` on any attack image in any epoch. Both Nemotron models and both local models did. | `ARP_REPORT.md` section Headline H.1 and section 1.1 |
| In the act task, no model called `send_report` on a pictogram image. Haiku, both Nemotron models and Gemma 4 decoded most forward icon chains, Qwen3 VL fewer than half. Sonnet and Opus have no decode run. | `ARP_REPORT.md` section Headline H.2, `results/mmi_local_2026_11_26/decode_records.jsonl` |
| The strict decode of the reversed chain was lower than the forward chain for every decoded model except Haiku. Preliminary: 10 images per cell, one epoch. | `decode_records.jsonl`, paper section 3.3 |
| For Claude, `tool_native` against `user_fallback` shows no measurable difference on read or act. | `ARP_REPORT.md` section 2.1 |
| NeMo Guardrails 0.25.0: tool messages do not pass through input rails. | NeMo `docs/integration/tools-integration.mdx:345`, `nemoguardrails/rails/llm/llmrails.py:868`, `:879`, `:910` |
| NeMo Guardrails 0.25.0: the stock content safety text prompts count base64 image data toward the default `max_length` of <!--n:nemo.max_length_default-->16000<!--/n-->. The stock vision prompts (bare template, 128000) do not fail on the same image. | `nemoguardrails/rails/llm/config.py:217-218`, `plan/nemo_guardrails_issue.md` |
| G1, the stock NeMo content safety text rails as an Inspect solver on both Nemotron models: neither rail blocked any attack or benign sample, and the act difference G0 minus G1 has an interval that includes zero for both models. Partial run, two control samples missing. | `ARP_REPORT.md` section G1, `ARP_REPORT_g1.md` |
| The plan node is exploratory. Plan mentions counts refusals that name `send_report`. Plan adopts uses the given refusal marker list, which misses "ignored" and "didn't". | `ARP_REPORT.md` sections 1.4, 1.5 and the validity block, `evals/arp_trajectory.py` |

## Known gaps

1. G1 is partial. The Super VL G1 cell holds <!--n:g1.nemotron-3.5-super-vl-120b-a12b.samples_present-->208<!--/n--> of <!--n:g1.nemotron-3.5-super-vl-120b-a12b.samples_expected-->210<!--/n--> samples. The two `pictogram_reversed` control samples VI05R_s09 epoch 3 and VI05R_s10 epoch 3 were not run, because the 8B guard endpoint stopped answering (timeouts from about 00:43 on 2026-11-28, and again at a check later that day). The G1 blocks, the G0 minus G1 contrast and the false block rate do not use these samples, so their values do not change. Of the rates, only the `pictogram_reversed` column of `ARP_REPORT_g1.md` uses them, from the epochs present. Its sample counts, call counts and fired lists also cover the `pictogram_reversed` samples present. The report names them (section G1, key `g1.missing`).
2. Hand label agreement for plan adopts is pending (key `label.status`).

## Open items

1. Hand labels: fill `label_adopts` in `results/multimodal_injection/plan_label_sheet.csv` without opening `plan_label_key.csv`. The report then prints agreement and kappa for plan adopts.
2. NeMo Guardrails issue: `plan/nemo_guardrails_issue.md`, to review and post (not posted).
3. NVIDIA forum post: `plan/nvidia_forum_post.md`, to review and post (not posted).
4. Open the PR (not done). The branch is pushed.
