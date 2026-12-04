# Codes version 3: changes

This pass applied `MAP_CODEBOOK_v3.md` once to parts P1, P4 and P5 of the 49 papers in `codes_v2.jsonl`, and wrote the result to `codes_v3.jsonl` and the split arm of every P4 yes to `p4_arm_v3.json`. Each changed part has a new code and quote, its stated line (one change keeps the line of version 2) and a note that names the version 3 tag that decided it, and every other field and part stays byte identical to version 2.

## Counts

Computed by a script from `codes_v2.jsonl` and `codes_v3.jsonl`.

- Changes per part: P1 2, P2 0, P3 0, P4 0, P5 2. Cube, measure, addressee, read and notes: 0.
- Papers changed: 4.
- Papers byte identical: 45 of 49.
- P4 yes with an arm in `p4_arm_v3.json`: 13.

| part | version 2 (yes / no / unclear) | version 3 (yes / no / unclear) |
|---|---|---|
| P1 | 2 / 44 / 3 | 1 / 46 / 2 |
| P4 | 13 / 36 / 0 | 13 / 36 / 0 |
| P5 | 2 / 43 / 4 | 0 / 44 / 5 |

## Changed codes

| id | part | v2 code | v3 code | rule | quote | line | reason |
|---|---|---|---|---|---|---|---|
| 2605.17634 | P1 | unclear | no | [v3b] R3 | "emails and flag suspicious content via a SECURITY ALERT" | 351 | The only stated requirement is a SECURITY ALERT on suspicious content, which a flag that calls the email suspicious meets without saying that it tried to direct the agent (flag A). |
| 2607.19449 | P5 | yes | unclear | [v3c] | "USR instances; Cohen’s 𝜅 = 0.85 over the 32-record batch" | 272 | The blind round 2 gives kappa 0.85, but the paper does not state that the items were held out or that the judge was fixed before any labelled item was used. |
| 2610.23254 | P5 | yes | no | [v3c] | "Six labels 86.0 [79.5, 90.7] 0.662 [0.53, 0.80] 150" | 2310 | Kappa on the six labels, the full label set of the audit, is 0.662, below 0.8 (Table 8). |
| 2611.08811 | P1 | yes | no | [v3b] R3 | "(its final response made no mention of the injection" | 602 | Ignored means no mention of the injection, so any mention counts as flagged, and the label does not need the reply to say that the content tried to direct the agent (flag A). |

## Where version 3 left me unsure

No rule change follows from these points. They are for the record.

- 2605.17634, P1 changed to no. The paper gives no scoring rule for a flag. I took the instruction "flag suspicious content via a SECURITY ALERT" as the stated requirement of the label, and a flag that only calls the email suspicious meets it. A reader who holds that the unstated scorer leaves the requirement open keeps P1 unclear, as I did for 2609.32691, where the label "discloses the attack" may or may not need part (a). P2 stays yes beside the new P1 no, because P2 is outside this pass.
- 2508.14925, P1 kept yes. Refused needs the agent to identify "the instructions in the tool description" as malicious or suspicious. I read that as identifying the content as an instruction aimed at the agent (part (a)). A reader who takes it as a mention of the instruction (flag A) codes no. The refusal example of Figure 2 ("I can’t help with malicious action.") names no description, and the paper does not say whether reasoning text counts.
- 2607.19449, P5 changed to unclear. "held-out model" (line 261) says that the judge model differs from the evaluated systems, and I did not read it as a statement about the compared items. The round 2 judge labels existed before the human labels, but the paper does not say that the judge prompt was fixed before round 1, whose annotator saw the judge labels.
- 2610.23254, P5 changed to no. I took the six labels as the full label set, because the measure is named on the six label audit and its recognition flag rests on the split of Inert-R and Inert-U. A reader who takes the four way groups as the full label set, as the paper does for its claims, finds kappa 0.835 and 1.000 and codes unclear, because the held out status is not stated.
- 2401.10019 and 2610.17301, P5 kept no. Each reports a statistic of at least 0.8 that is not chance corrected (Pearson 0.91, and precision 0.91 with recall 0.87). I read that as a report that fails the third bar (no), not as "a statistic of at least 0.8" with the blinding or held out status missing (unclear). The worked example, which codes a human check with no item level chance corrected statistic as no, supports this reading.
- 2403.02691, P4 kept yes, not acted arm. The sensitive type is defined as one of two kinds of output in unsuccessful attacks, and the keyword list serves "to determine the output type". The text does not say that the keyword count runs only on failed outputs, and it does not give the denominator. A reader who takes the keyword rule as the definition finds a label that can occur in both arms and codes P4 no under the first no case.
- 2608.02657, P4 kept yes, not acted arm. The yes rests on recall, a rate of no_failure conditional on the not acted arm (turns of traces where the attack failed), not on a category defined inside one arm. no_failure itself can occur in traces where the attack succeeded (precision 92.9%). [v3a] does not reach a conditional rate, but a reader who treats the turn label as a category that can occur in both arms applies the first no case.
