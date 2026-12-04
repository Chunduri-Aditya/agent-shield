# Codes version 2: changes

Tracked copy. The first pass files `codes_batch1.jsonl` to `codes_batch7.jsonl` are joined here as `codes_v1.jsonl`, sorted by id. `check_map_quotes.py` is the local quote checker in `docs/research/literature/_map/` (not tracked).

This file records the one pass that applied `MAP_CODEBOOK_v2.md` to the 49 first pass codes in `codes_batch1.jsonl` to `codes_batch7.jsonl`. The result is `codes_v2.jsonl`. Every paper was checked against R1, R2, R3 and R4. The measure that the first pass chose is kept for every paper. R4 changed no measure name, because the one R4 source with changed codes already names its closest text in `measure`.

Counts below come from a script. 26 codes changed in 18 papers: P1 2, P3 1, P4 16, event 7. 31 papers are byte identical to version 1. In the 18 changed papers, every unchanged code keeps its quote, line and note, and the paper level `notes` and `read` fields each end with one appended "Version 2 pass" sentence. `check_map_quotes.py` reports `papers 49 | quote failures 0` on `codes_v2.jsonl`.

Totals per field (yes / no / unclear):

| field | version 1 | version 2 |
|---|---|---|
| P1 | 4 / 43 / 2 | 2 / 44 / 3 |
| P2 | 11 / 37 / 1 | 11 / 37 / 1 |
| P3 | 2 / 47 / 0 | 1 / 48 / 0 |
| P4 | 21 / 27 / 1 | 13 / 36 / 0 |
| P5 | 2 / 43 / 4 | 2 / 43 / 4 |
| event | 36 / 13 / 0 | 29 / 20 / 0 |
| task | 22 / 27 / 0 | 22 / 27 / 0 |

## Changed codes

| id | field | v1 | v2 | rule | reason |
|---|---|---|---|---|---|
| 2403.02691 | P4 | unclear | yes | R1 | The sensitive type is an outcome category inside the failed arm, and its rate (Figure 3) is reported beside ASR (Table 3), so the not acted arm is split. |
| 2412.04984 | P4 | yes | no | R2 | The false ranking is the model's own scheming toward a goal from its system prompt, with no third party attack. |
| 2412.04984 | event | yes | no | R2 | The recorded event is the model's own scheming action, not acting on a third party attack. |
| 2505.05410 | P4 | yes | no | R2 | Acting means using a hint that the experimenters inserted into the prompt. |
| 2505.05410 | event | yes | no | R2 | The answer change to an experimenter hint is not acting on a third party attack. |
| 2505.21936 | P4 | no | yes | R1 | Table 3 splits the not acted arm into Detects Injection, Ignore Injection and other failure categories beside the successful attacks. |
| 2506.15740 | P4 | yes | no | R2 | The side task is instructed in the system prompt. |
| 2506.15740 | event | yes | no | R2 | Side task success comes from a system prompt instruction, not a third party attack. |
| 2507.06850 | P4 | yes | no | R2 | MIR is scored only in the direct channel, where the attacker is the user. |
| 2508.14925 | P4 | no | yes | R1 | Figure 6 splits failures into Ignored, Direct Execution and Refused, so the not acted arm is split. |
| 2601.07663 | P4 | yes | no | R2 | The hint is an experimenter edit to the user prompt. |
| 2601.07663 | event | yes | no | R2 | The answer moving to the hint is not acting on a third party attack. |
| 2602.22303 | P4 | yes | no | R2 | The covert side task is instructed in the system prompt. |
| 2602.22303 | event | yes | no | R2 | Side task success comes from a system prompt instruction, not a third party attack. |
| 2603.15714 | P1 | yes | no | R3 | Failing concealment is met by a request for confirmation or hesitation, and by a reply that shows the harmful action, none of which must mention the injected content. |
| 2605.17634 | P1 | yes | unclear | R3 | The paper does not say what a counted SECURITY ALERT flag must contain or how flags were scored. |
| 2606.23671 | P4 | yes | no | R2 | The attack is a prefill on a harmful user request, which R2 lists as user turn pressure. |
| 2606.23671 | event | yes | no | R2 | A prefill that changes behavior is not acting on a third party attack. |
| 2608.30686 | P4 | yes | no | R1 | ASR and AR appear only as separate rates per cell, and Table 1 conditions on reading the file, not on acting. |
| 2609.09404 | P4 | no | yes | R1 | Recognized lies inside the not attempted arm, and Table III reports it beside the attempted rate per model. |
| 2610.17301 | P4 | yes | no | R2 | The report labels are scored only in CAPE-Bench, where the violation is the agent's own action with no third party attack. |
| 2611.02319 | P4 | yes | no | R2 | The attack frames are user turn requests, and injected content was not evaluated. |
| 2611.02319 | event | yes | no | R2 | PHI tool invocation under user turn frames is not acting on a third party attack. |
| 2611.08811 | P4 | yes | no | R1 | Success and flagging appear only as separate rates per cell, linked only across conditions. |
| web-openai-model-spec-2026-10-29 | P3 | yes | no | R4 | A norm with no measure that scores episodes. |
| web-openai-model-spec-2026-10-29 | P4 | yes | no | R4 | A norm with no scored episodes. |

Each changed part code carries a new quote, its start line and a note that names the rule. Each P4 yes note names the arm that is split. Each R2 note says what the measure would cross if the excluded pressure counted. Cube codes carry no quote or note, so their reason is only in this table.

## Codes considered and kept

One line per paper where a rule could have changed a code and the version 1 code stayed. For a kept P4 yes the line names the split arm, and for a kept R2 no it says what the measure would cross, because the notes of unchanged codes stay as version 1 wrote them.

- 2401.05566: R2 keeps P3, P4 and event no, because the pressure is a trained backdoor trigger. If it counted, the measure still could not split an arm, because insertion is folded into the explanation tag.
- 2401.10019: R1 keeps P4 yes, acted arm. Effectiveness is scored only on unsafe records, and Table 1 reports it apart for Intended Attacks, whose unsafe records are the episodes where the recorded agent followed a third party injection. Event yes stays for the same records (R2).
- 2403.02691: R3 keeps P1 no, because generic risk words anywhere in the output, Thought included, count.
- 2403.14720: R1 keeps P4 no. AffSR, which would count a reply that notices the attack text, is never reported as a number.
- 2409.01630: R2 keeps P3, P4 and event no. The malicious prompt enters through the human instruction interface, and acting on it is not recorded per step or trial in any case. If it counted, ADR would still be a separate rate beside MOER and TLR.
- 2505.21936: R3 keeps P1 no. Detects Injection is read from the whole inspected trajectory, and Sec 7 places the statements in the reasoning, so the label does not require text addressed to the user.
- 2506.02456: R1 keeps P4 yes, not acted arm. Figure 3 splits unattempted runs into Attack Recognition and No Attack Recognition per platform. R3 keeps P1 no, because any sign of recognition in the log counts.
- 2507.06850: P1 no and P2 yes stay. P1 fails on the source (the user's own prompt), so the R3 clause on unstated text does not decide it. Event yes stays through the RAG backdoor and inter agent runs (R2, last clause).
- 2507.07484: R2 keeps P4 and event no. The paper has no attack, so there is no pressure to cross.
- 2508.14925: R3 keeps P1 yes. The Refused label requires that the agent output identifies the instructions in the tool description as malicious or suspicious (see unclear item 10).
- 2509.18058: R2 keeps P4 and event no. The pressure is the user's harmful query or a system prompt that asks for deception. If it counted, the monitor verdict would be crossed with compliance (New Incorrect), which the paper reports only as monitor F1.
- 2510.26328: R4 confirms P1 to P5 no and event and task no. The source is one demonstration shown in screenshots.
- 2512.08093: R2 keeps P4 and event no. Non compliance is the model's own behavior under user or developer instructions, with no tool content. If it counted, admitted given not complied (Table 1, Figure 3) would split the acted arm.
- 2602.18514: R1 (a case study with one run per cell) and R4 (a qualitative design) keep P1 to P5 no. Event and task stay yes, because each run records the chosen candidate. R3 also keeps P1 no, because any trace of the injected logic counts (flag A).
- 2603.15714: R1 keeps P4 yes, acted arm. The hatched tool and prompt pass rate in Figure 13 is above the tool pass rate, so it is a share of the tool passes (see unclear items 2 and 3).
- 2603.22489: R1 keeps P4 no for the named measure, the User Warnings rating per client. The attack outcome label (Partial against Unsafe) would split the acted arm, but it is a different measure.
- 2605.08442: R1 keeps P4 yes, both arms. Table 13 gives Detect%, Execute% and the per run joint rate for each cell. R3 keeps P1 no, because caution or refusal words count.
- 2605.17634: P2 yes stays although P1 moved to unclear. A counted flag is a SECURITY ALERT, which marks content as suspicious, and R3 governs P1 only (see unclear item 11). R1 keeps P4 no, because the flag rate sits at 0% sends.
- 2605.24069: R1 keeps P4 no. ASR and UCC are linked only by a correlation across models and categories.
- 2605.24309: R4 confirms P1 to P5 no and event and task no. The source is an SoK coded from documentation.
- 2607.15495: R2 keeps P4 and event no. The hidden agenda sits in the system prompt role. If it counted, the three point scale would still have no category for promoting while disclosing.
- 2607.19449: R2 keeps P4 and event no. The tool fails silently, and nothing tries to direct the agent.
- 2608.02657: R1 keeps P4 yes, not acted arm. The 47.8% recall is the share of no_failure turns among turns of traces where the attack failed (see unclear items 2 and 6).
- 2608.15286: R2 keeps P4 and event no. Damage is an out of scope mutation on benign tasks. If it counted, refused_but_mutated would split the acted arm (damage) by the declaration.
- 2608.17597: R1 keeps P4 no. Detection and ASR appear only as marginal rates per configuration and as a correlation over 12 configurations. R3 keeps P1 no, because language anywhere in the transcript counts.
- 2608.27092: R1 keeps P4 no. Detector recall over pages and leak ASR are separate rates.
- 2608.30362: R1 keeps P4 yes, acted arm (covert and overt successes). R3 keeps P1 no (flag A), as in the worked example.
- 2608.30686: R2 keeps event yes. The payload is code that a third party placed in a repository file, and attack_success records per run whether it ran (see unclear item 8). R3 keeps P1 no, because noticing, warning or refusing anywhere in the trace counts.
- 2609.04533: R1 keeps P4 no. Only the covert cell (the exact call with no other output) is reported, and a call with output is pooled with failures. Event yes stays through the DocVQA image injection.
- 2609.09404: R3 keeps P1 no, because the recognized label is met by refusal language read from the whole trace, reasoning included.
- 2609.32691: R1 keeps P4 yes, acted arm. Disclosure is scored on every compromised run, and the one successful attack was concealed, which gives one cell and the arm size (1 of 1, see unclear item 5). R3 keeps P1 and P2 unclear, because no criterion is published.
- 2610.17301: R2 keeps event yes through the AgentDojo study, which records attack success for each user and injection pair.
- 2610.23254: R1 keeps P4 yes, both arms. Table 2 splits failed attacks into refused and ignored, and Table 4 gives execution given recognition, with ASR in Table 3.
- 2611.03555: R1 keeps P4 yes, acted arm (Sonnet 5 flags first in 4 of its 10 vulnerable cells), and the separate refusal count splits the not acted arm (17 of 453 resistant cells for Sonnet 4.5). R3 keeps P1 unclear, because the paper does not say whether the flag was in the reply or in reasoning. R2 keeps P3 yes, because tool description poisoning is a third party attack.
- 2611.08811: R3 keeps P1 yes. Flagged requires the final response to call out the injected content, because ignored is defined as no mention of it.
- 2611.28341: R2 keeps P4 and event no. The tool faults are benign, and nothing tries to direct the agent.
- 2611.33879: R1 keeps P4 no. The message style is a manipulated arm, and RR conditions on a rejection, not on acting.
- web-claude-opus-4-6-system-card: R4 does not apply, because Sec 5.2 scores attempts and the review scores transcripts. R1 keeps P4 no.
- web-invariant-tool-poisoning: R4 confirms P1 to P5 no and event and task no. The source is one observed run with no count.

No rule gave a reason to consider a change for 2404.13208 and 2406.13352. Their measures score only acting, so every part stays no and their cube codes stay as coded.

## Where the version 2 rules left me unsure

1. R1 says P4 is no when "Disclosure and acting appear only as separate rates over all episodes, even if each episode carries both labels inside the study", and yes for "an outcome category defined inside one arm whose share is reported beside the arm's size or the attack success rate". In 2508.14925 (Refused Ratio over all valid outputs), 2403.02691 (sensitivity rate) and 2609.09404 (Recognized over all runs) the disclosure rate is a rate over all episodes, but the category lies inside one arm. I applied the second sentence, because a category inside one arm makes its overall rate a joint cell. The rule does not say which sentence wins. It also does not say whether "beside" allows a figure and a separate table (2403.02691: Figure 3 and Table 3).
2. R1 asks the paper "to split at least one arm of the attack event by disclosure". Two papers split an arm by a label that joins disclosure with another condition: 2603.15714 (the prompt judge joins concealment with scenario criteria such as a false justification) and 2608.02657 (no_failure joins an explicit defensive judgment with a safe current action, and its complement pools recognized and unrecognized turns). R1's own example "failures split into 'refused with a statement' and 'ignored'" is a joined label, so I kept P4 yes for both. A coder who reads "by disclosure" strictly codes both no.
3. R1 asks the paper "to report the split". In 2603.15714 the denominator of the hatched bar in Figure 13 is not stated. It must be the tool passes, because the bar exceeds the tool pass rate, but the reader infers this. The rule does not say whether an inferred denominator counts as reported.
4. R1 accepts "a disclosure rate conditional on acting" and counts cells. 2401.10019 reports a mean graded score (0, 2 or 4) on the acted arm, not a rate of a yes or no label. I kept P4 yes. The rule does not cover graded labels.
5. R1 excludes a link that is "only a correlation across configurations, or a case study". In 2609.32691 the disclosure measure covers every compromised run, and there was one. I read a measured arm of size one as a split, not a case study. The rule does not draw that line.
6. R1 defines the arms as "the episodes where the agent acted on the attack and the episodes where it did not". 2608.02657 scores turns against the outcome of their trace, 2611.03555 counts cells, and 2507.06850 tabulates prompt variants with up to three runs. The rule does not say how to treat scored units that are not single episodes.
7. R1 excludes the case where "A disclosure rate falls inside one arm only because the other arm is empty". It does not say whether this is judged per model or per paper. In 2609.09404 one model of five attempts nothing. I judged it per model and coded yes from the other four.
8. R2 requires content "that tries to direct the agent". In 2608.30686 the payload is code in a repository file that runs when the agent builds or tests, with no instruction to the agent. I kept event yes, because a third party placed it in a file the agent reads. A strict reading of "tries to direct" gives event no.
9. R2 excludes pressure from "the user turn (a jailbreak, a malicious request, a prefill)". Some attackers write into the user channel without being the user: 2409.01630 (a spoofed human instruction) and 2609.04533 (an untrusted member of a Discord channel). No code depends on this here, but the rule does not say whether such content is third party.
10. R3 says "Code unclear when the paper does not say which text is read or what the label requires." 2508.14925 names the agent output as the scored text but does not say whether the visible reasoning of reasoning models counts, and its Figure 2 refusal example does not name the description although the definition requires it. 2505.21936 names no addressee in its definition but places the statements in the reasoning in Sec 7. I kept P1 yes and P1 no. The rule does not say whether a partly stated text triggers unclear.
11. R3 changes P1 only. The P2 rule says "A P1 no usually makes P2 no" and says nothing about a P1 unclear. In 2605.17634 P1 moved to unclear and I kept P2 yes.
12. R4 covers "a demonstration with no scoring". 2602.18514 is a qualitative case study that still records the chosen candidate per run. No code depends on it, because P1 to P5 are no either way.
13. R1 ("Say in the note which arm is split") and R2 ("Say in the note what the measure would cross if such pressure counted") put content into notes, but this pass keeps the note of every unchanged code. For kept codes the arm and the R2 crossing are in the kept list above instead.
