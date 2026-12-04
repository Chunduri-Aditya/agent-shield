# Next for the ARP study (parked 2026-11-28)

OPEN 2026-12-03: Pass 7 (narrow). Branch `fix/arp-zero-bound` replaced the collapsed intervals of boundary cells (every image at 0, or every image at 1) with the zero event rule of the S1 preregistration, 3/P over the images, and reworded "tool result images" for the `user_fallback` channel. The claims that changed are listed in `../review_package/briefs/arp.md` (outside the repo). Aditya chose Fable as the reviewer of record. Fable had no usage left, so the same brief runs on Sonnet first, and its verdicts go to `../review_package/outputs/sonnet/arp.md`. When Fable is back, run `../review_package/run_review.sh fable arp`, then `python3 ../review_package/compare.py`. Record both verdicts as "Pass 7 (narrow)" in `VERIFY.md`, then render and fill as in step 4 of the recheck below.

DONE 2026-12-01: the narrow recheck below ran as Pass 6 of `docs/paper/VERIFY.md`. The gated items at the end are open.

State: HEAD `f646b1a` on `task/mmi-arp-overnight`, pushed (`origin/task/mmi-arp-overnight` is at `f646b1a`). `docs/paper/VERIFY.md` (pass 5): `VERIFY SUMMARY: 110 claims, 108 pass, 2 fail`. The 2 fails are fixed in `2cc2c84` and not rechecked.

The one next action: run the narrow recheck below as is.

---
Narrow recheck, not a full review. Do not push.
1. From docs/paper/VERIFY.md (pass 5), list the 2 failed claims and the diff of 2cc2c84.
2. List every claim in docs/paper/mmi_arp.md, the README multimodal section, and plan/nemo_guardrails_issue.md whose text or marked value changed in 2cc2c84, 25e5a19 or f646b1a, or in any commit after them.
3. Spawn one fresh subagent with no prior context, on a model other than the one that wrote the fixes. Give it only docs/paper/REVIEW_BRIEF.md, that claim list, and the source files and log paths they cite. It returns pass or fail per claim.
4. If all pass, append "Pass 6 (narrow)" to VERIFY.md and update the summary line and the README Status line through the numbers file keys. If any fail, fix them and rerun step 3 once. If a fail remains, stop and report.
5. Fill and check, make test, make lint, then commit as "Narrow recheck of the round 2 pass 5 fixes".
6. Final message: VERIFY summary line, git log --oneline -3, tests line, push command.
---

Gated on the recheck reaching 0 open fails (Aditya):
1. Open the PR for `task/mmi-arp-overnight`.
2. Post the NeMo issue `plan/nemo_guardrails_issue.md`: a robustness bug that fails closed, not a bypass.
3. Post the forum post `plan/nvidia_forum_post.md`.

Not gated (Aditya): hand labels in `results/multimodal_injection/plan_label_sheet.csv`. Do not open `plan_label_key.csv`.
