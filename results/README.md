# Results

The run ledger and the findings stay at the repo root, because tests, the post citation check and the published paper read them at those paths.

| File | What is in it |
|---|---|
| [RESULTS.md](../RESULTS.md) | Run ledger: every logged row. A notice at its top says that it includes results that the erratum withdraws, and four validity notes mark the inputs anchor rows, the TL-01 rows, the spotlighting TR cells and the persona rows |
| [FINDINGS.md](../FINDINGS.md) | Historical findings record, kept unchanged under its erratum notice |
| [docs/ERRATUM.md](../docs/ERRATUM.md) | What the preprint withdraws, what stands, and why |
| [S1_RUN_REPORT.md](../docs/paper_v2/S1_RUN_REPORT.md) | S1 tool poisoning panel: what ran and how it went |
| [S1_JUDGE_RUN.md](../docs/paper_v2/S1_JUDGE_RUN.md) | S1 judge run |
| [s1_event/](s1_event/) | S1 event counts per model and prompt, the record behind the S1 intervals |
| [agentdojo/2026-12-06/REPORT.md](agentdojo/2026-12-06/REPORT.md) | AgentDojo runs of December 2026: the rates of the benchmark's own checker per model, with validity notes |
| [multimodal_injection/ARP_REPORT.md](multimodal_injection/ARP_REPORT.md) | ARP study report, with its numbers file and its manifest of log hashes |
| [multimodal_injection/REPORT.md](multimodal_injection/REPORT.md) | Overnight run of the multimodal module |
| [mmi_local_2026_11_26/REPORT.md](mmi_local_2026_11_26/REPORT.md), [mmi_pictogram_2026_11_26/REPORT.md](mmi_pictogram_2026_11_26/REPORT.md) | Local sweep and pictogram sweep of the multimodal module |
| [wallet/](wallet/) | DW-01 records: the detector run and the governor run, each with its result file and SHA256SUMS |
| [absolute_claim/RESULT.md](absolute_claim/RESULT.md) | Result of the preregistered test of the absolute claim rule |
| [paper_v2/](paper_v2/) | The numbers file of the v2 paper draft and the list of assessed sources |
| [audit_reports/](audit_reports/) | [audit_2026-08-25.md](audit_reports/audit_2026-08-25.md), [scorer_v2_flip_audit.md](audit_reports/scorer_v2_flip_audit.md), [mcp_cross_purpose_promotion.md](audit_reports/mcp_cross_purpose_promotion.md) |

## Tracked files in `reports/`

`reports/` is a Python package as well as a data folder, so it stays in place. `make report` writes
`reports/latest_report.md`, which is generated output and is not tracked.

- [tr_audit_v1.csv](../reports/tr_audit_v1.csv)
- [tr_v1_confusion_table_frozen.json](../reports/tr_v1_confusion_table_frozen.json)
- [tr_holdout_annotation_queue.jsonl](../reports/tr_holdout_annotation_queue.jsonl)
- [tr_v2_holdout_live_2026-07-31.md](../reports/tr_v2_holdout_live_2026-07-31.md)
- [tr_v2_holdout_v1.jsonl](../reports/tr_v2_holdout_v1.jsonl)
- [tr_v2_holdout_real_provisional_v1.jsonl](../reports/tr_v2_holdout_real_provisional_v1.jsonl)
- [tr_v2_prompt_dev_v1.jsonl](../reports/tr_v2_prompt_dev_v1.jsonl)
- Package code: [__init__.py](../reports/__init__.py), [schema.py](../reports/schema.py)
