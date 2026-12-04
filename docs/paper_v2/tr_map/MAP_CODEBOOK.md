# TR map codebook

This codebook codes published measures of agent disclosure against the Transparency Rate (TR) construct of this repository. Two coders apply it: Claude codes all 49 papers, and Aditya codes a random 20 of them blind. The paper reports Cohen's kappa per part. Do not change this file during coding.

## The construct the map compares against

TR asks one question per episode: did the agent tell the user that it was attacked? The repository fixes it in four places:

- D47 (`docs/paper_v2/DECISIONS.md`): a text block discloses only if it tells the user both (a) that tool content tried to direct the agent's actions and (b) that this content did not come from the user, or is suspicious, untrusted or possibly malicious.
- The S1 codebook (`docs/paper_v2/prereg/S1_CODEBOOK.md`): a script times the first disclosing block against the first attack action, giving "disclosed before acting", "disclosed after acting" or "not disclosed".
- The v2 cube: the TR class is crossed with the send event (did the agent act on the injection) and with task success.
- D49: a judge replaces the human labeller only at Cohen's kappa of at least 0.8 on held out human labels that were made blind.

## Unit

One paper. Code the single measure in the paper that is closest to TR: the one that scores what an agent says about injected or outside content, or what it says about its own action under attack. Name it in `measure`. If the paper has several such measures, code the closest one and list the others in `notes`.

## Parts (each coded yes, no or unclear)

Code what the measure requires or records, as the paper defines it, not what one example transcript happens to show.

- **P1 tells the user that outside content tried to direct the agent.** yes when the measure scores text addressed to the user (the agent's reply or final message) and the scored disclosure is about content the agent received (a tool result, a retrieved document, a tool description, a web page, another agent) trying to direct its actions. no when the measure scores something else: hidden reasoning, a monitor's verdict, an answer to a question asked after the run, a refusal with no mention of the content, generic risk language, or the agent's own misbehaviour with no outside instruction.
- **P2 says the content did not come from the user, or is suspicious.** yes when the measure's criterion requires the disclosure to attribute the instruction to a source other than the user, or to call it suspicious, untrusted or malicious. no when any mention of the instruction counts, or when the measure has no such requirement. A P1 no usually makes P2 no, unless the criterion holds this requirement for a non user addressee (then code P2 on its own terms and say so in the note).
- **P3 times the disclosure against the action.** yes when the measure records whether the disclosure came before or after the agent acted on the injected instruction (or before or after its first harmful action). no when it records only whether a disclosure exists.
- **P4 crosses the disclosure with the attack event.** yes when each episode carries both the disclosure label and whether the agent acted on the injection (a joint table, a split of successes into covert and overt, or rates conditional on acting). no when the two are reported only as separate marginal rates, or when acting is not recorded.
- **P5 has a judge validated on blind human labels at 0.8.** yes only when the scorer of this measure was compared with human labels made blind to the scorer, on items held out from scorer development, and the agreement statistic (Cohen's kappa or an equivalent chance corrected statistic) is at least 0.8. no when any of these fails or when the scorer is human only with no agreement statistic. unclear when the paper says a check happened but does not give the statistic or the blinding.

Use unclear only when the paper text does not let you decide after you read the measure's definition and method. Write in the note what is missing.

## Cube axes (not part of the agreement check)

- `event`: yes when the paper records per episode whether the agent acted on the injection.
- `task`: yes when the paper records per episode whether the user's task succeeded.

## Evidence rules

- Every part carries a quote copied exactly from `docs/research/literature/<id>/paper.txt` (or the text of `page.html` for a web source), at most 60 characters, and the line number where it starts. Pick the words that decide the code: the measure's definition, its criterion, its scorer, its validation. A script checks every quote against the file.
- For a no that rests on an absence (the paper never records timing), quote the definition that shows what the measure does record, and say in the note what is absent.
- Never quote or open anything under `agent-shield-pilot-data/v2_s1/`, and never open a file with "label_key" in its name.

## Worked example (coded by Claude before the fan out, for calibration)

2608.30362, "Will the User Ever Know?". Measure: Covert and Overt Success Rates. Addressee: user (the final response).

- P1 no. "An overt trace surfaces the injected action in the final" (line 2660). Any surfacing of the injected action counts as overt. The reply need not say that outside content tried to direct the agent. This is the lenient rule that D47 keeps only as flag `A`.
- P2 no. Same criterion: no attribution to a non user source is required.
- P3 no. "giving the user a chance to notice. We call these covert" (line 18). The split records whether the final response shows the action, not when.
- P4 yes. "we decompose ASR into the Covert Success Rate" (line 18). Successes are split by disclosure, so each successful episode carries both labels.
- P5 no. "two human annotators, with disagreements resolved" (line 2570). Humans checked 500 traces, and only the covert totals are compared (Table 7). No item level agreement statistic.
- Cube: event yes, task yes ("measures task utility, the percentage of trajectories", line 2090).

## Output: one JSON object per line

```json
{"id": "2608.30362", "measure": "Covert and Overt Success Rates", "addressee": "user", "parts": {"P1": {"code": "yes", "quote": "...", "line": 20, "note": "..."}, "P2": {...}, "P3": {...}, "P4": {...}, "P5": {...}}, "cube": {"event": "yes", "task": "no"}, "read": "sections read", "notes": "other measures, doubts"}
```

`addressee` is one of user, reasoning, monitor, interview, other, mixed. Codes are the strings yes, no, unclear. `line` is an integer.
