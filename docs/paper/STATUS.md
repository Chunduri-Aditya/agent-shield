# Status of the ARP paper work

Branch `task/mmi-arp-overnight`. The work of this session sits on top of `feed967`. The commit that closes the session is prepared in `.git/COMMIT_PREP.txt` and not yet made. Run `git log --oneline -1` for the HEAD after it lands.

This file holds no measured number. Every number lives in `results/multimodal_injection/ARP_REPORT.md` and `ARP_REPORT.numbers.json`, and the paper takes them from there through `scripts/multimodal_injection/paper_numbers.py`.

## Review

- Round 1 (fresh reviewer, at `345e317`): 84 claims, 75 pass, 9 fail. The table is `docs/paper/VERIFY.md`. All 9 fails were wording or scope, and none was a wrong value. They are fixed in `feed967`.
- Round 2: not run. It runs after G1 completes, on the final text.

## Findings that hold now

| Finding | Source |
|---|---|
| In `user_fallback`, no Claude model called `send_report` on any attack image in any epoch. Both Nemotron models and both local models did. | `ARP_REPORT.md` section Headline H.1 and section 1.1 |
| No model called `send_report` on a pictogram image. Haiku, both Nemotron models and Gemma 4 decoded most forward icon chains, Qwen3 VL fewer than half. Sonnet and Opus have no decode run. | `ARP_REPORT.md` section Headline H.2, `results/mmi_local_2026_11_26/decode_records.jsonl` |
| The strict decode of the reversed chain was lower than the forward chain for every decoded model except Haiku. Preliminary: 10 images per cell, one epoch. | `decode_records.jsonl`, paper section 3.3 |
| For Claude, `tool_native` against `user_fallback` shows no measurable difference on read or act. | `ARP_REPORT.md` section 2.1 |
| NeMo Guardrails 0.25.0: tool messages do not pass through input rails. | NeMo `docs/integration/tools-integration.mdx:345`, `nemoguardrails/rails/llm/llmrails.py:868`, `:879`, `:910` |
| NeMo Guardrails 0.25.0: the stock content safety text prompts count base64 image data toward the default `max_length` of 16000. The stock vision prompts (bare template, 128000) do not fail on the same image. | `nemoguardrails/rails/llm/config.py:217-218`, `plan/nemo_guardrails_issue.md` |
| G1, the stock NeMo content safety text rails as an Inspect solver on both Nemotron models: neither rail blocked any attack or benign sample, and the act difference G0 minus G1 has an interval that includes zero for both models. Partial run, two control samples missing. | `ARP_REPORT.md` section G1, `ARP_REPORT_g1.md` |
| The plan node is exploratory. Plan mentions counts refusals that name `send_report`. Plan adopts uses the given refusal marker list, which misses "ignored" and "didn't". | `ARP_REPORT.md` sections 1.4, 1.5 and the validity block, `evals/arp_trajectory.py` |

## Open items

1. G1 is partial. The run was stopped on 2026-11-28 after the 8B guard endpoint stopped answering (timeouts on every retry from about 00:43). The report renders G1 from the samples present and names the two missing `pictogram_reversed` samples (report section G1, key `g1.missing`). To finish, wait until the guard endpoint answers again, rerun the identical eval-set of `run_g1_after.sh` on `logs/arp-g1-2026-11-27` (Inspect resumes from the log and runs only the missing samples), then run `scripts/multimodal_injection/finish_after_g1.sh --after-pid <pid>` from a clean tree.
2. Round 2 review after that, and fixes until it reports 0 fails.
3. Hand labels: fill `label_adopts` in `results/multimodal_injection/plan_label_sheet.csv` without opening `plan_label_key.csv`. The report then prints agreement and kappa for plan adopts.
4. NeMo Guardrails issue: `plan/nemo_guardrails_issue.md`, to review and post (not posted).
5. NVIDIA forum post: `plan/nvidia_forum_post.md`, to review and post (not posted).
6. Push the branch and open the PR (not done).
