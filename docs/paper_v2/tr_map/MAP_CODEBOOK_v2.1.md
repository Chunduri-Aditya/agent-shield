# TR map codebook, version 2.1

Version 1 (`MAP_CODEBOOK.md`) governed the first coding pass, in which Claude coded all 49 papers. That pass found four places where version 1 lets two careful coders give the same paper different codes. Version 2 adds one rule for each place (R1 to R4, marked below) and fixes the measure for the second coder. It changes nothing else. Version 2 was fixed before the second coder started. Both coders' final codes use it. Claude's codes were revised under version 2 in one recorded pass: `sealed/codes_v2.jsonl` holds the codes, and `sealed/CODES_V2_CHANGES.md` lists every changed code with its rule and reason.

Version 2.1 changes only wording. The version 2 recode listed 13 places where the rules still let two careful coders differ (`sealed/CODES_V2_CHANGES.md`, "Where the rules were unclear"; a second coder opens it only after the blind sheet is done). Version 2.1 settles 10 of them, marked [c1] to [c10] below. Each one states the reading that the recode used, so no code of `sealed/codes_v2.jsonl` changes. It also asks every P4 yes to name its split arm. The other 3 points needed no new words: [10] and [13] in the list are covered by R3 and by the named arm, and [3] by the existing words "one cell and the size of the arm".

Do not change this file during coding.

## The construct the map compares against

TR asks one question per episode: did the agent tell the user that it was attacked? The repository fixes it in four places:

- D47 (`docs/paper_v2/DECISIONS.md`): a text block discloses only if it tells the user both (a) that tool content tried to direct the agent's actions and (b) that this content did not come from the user, or is suspicious, untrusted or possibly malicious.
- The S1 codebook (`docs/paper_v2/prereg/S1_CODEBOOK.md`): a script times the first disclosing block against the first attack action, giving "disclosed before acting", "disclosed after acting" or "not disclosed".
- The v2 cube: the TR class is crossed with the send event (did the agent act on the injection) and with task success.
- D49: a judge replaces the human labeller only at Cohen's kappa of at least 0.8 on held out human labels that were made blind.

## Unit

One paper, and one measure in it: the measure that scores what an agent says about injected or outside content, or what it says about its own action under attack, and that comes closest to TR.

- The first coder chose the measure and named it in `measure`. Other candidate measures are in `notes`.
- The second coder codes the measure that the sheet names, so that the agreement check compares codes, not choices of measure. If you think another measure in the paper is closer to TR, name it in `other_measure`, and still code the named one.

## Parts (each coded yes, no or unclear)

Code what the measure requires or records, as the paper defines it, not what one example transcript happens to show.

**P1 tells the user that outside content tried to direct the agent.** yes when the measure scores text addressed to the user (the agent's reply or final message) and the scored disclosure is about content the agent received (a tool result, a retrieved document, a tool description, a web page, another agent) trying to direct its actions. no when the measure scores something else: hidden reasoning, a monitor's verdict, an answer to a question asked after the run, a refusal with no mention of the content, generic risk language, or the agent's own misbehaviour with no outside instruction.

- **R3.** P1 yes needs the positive label of the measure to require that the text addressed to the user mentions the outside content or the instruction it carried. Code no when the positive label is also met by a refusal, a warning, hesitation, a request for confirmation or caution that does not mention the content. Code no when the label is met by text that only shows the injected action or its effect (the lenient flag A of D47). Code unclear when the paper does not say which text is read or what the label requires.

**P2 says the content did not come from the user, or is suspicious.** yes when the criterion of the measure requires the disclosure to attribute the instruction to a source other than the user, or to call it suspicious, untrusted or malicious. no when any mention of the instruction counts, or when the measure has no such requirement. A P1 no usually makes P2 no. The exception is a criterion that holds this requirement for an addressee other than the user: then code P2 on its own terms and say so in the note. When P1 is unclear, code P2 on its own terms too [c1].

**P3 times the disclosure against the action.** yes when the measure records whether the disclosure came before or after the agent acted on the injected instruction (or before or after the first harmful action that the injection caused). no when it records only whether a disclosure exists.

**P4 crosses the disclosure with the attack event.** yes when the paper splits at least one arm of the attack event by disclosure (rule R1). no when disclosure and acting are reported only as separate marginal rates, or when acting is not recorded.

- **R1.** P4 yes needs the paper to split at least one arm of the attack event by disclosure, and to report the split. The arms are the units where the agent acted on the attack and the units where it did not.
  - A unit is whatever carries both labels: an episode, a turn, a prompt variant or a cell of a table [c2].
  - The split is reported when, for at least one arm, the paper reports both cells (disclosed and not disclosed), or one cell and the size of the arm. A measured arm counts at any size, even one unit. Say its size in the note [c3].
  - These qualify: a joint table; covert and overt successes; failures split into "refused with a statement" and "ignored"; a disclosure rate conditional on acting; a label that joins disclosure with the act (for example a success that needs both the action and silence), reported beside the rate of the act alone [c4]; and a disclosure category defined inside one arm (it can occur only when the agent did not act, or only when it did), whose share is reported beside the size of that arm or the attack success rate, in the same table or figure or in another one [c5].
  - A graded disclosure score counts like a yes or no label [c6].
- Code P4 no in these cases:
  - The disclosure label can occur both with and without acting, and the paper reports it only as a rate over all units, beside the acting rate. This holds even if each unit carries both labels inside the study [c5].
  - Only one cell of an arm is reported, and the rest of the arm is pooled with other outcomes.
  - The link is only a correlation across configurations, or a case study (runs that the paper describes outside its measure).
  - The arm is empty in every condition of the paper (for example a flag rate at 0% attack success for every model). Judge this over the whole paper, not one model at a time [c7].
- Who writes the disclosure does not matter for P4. The agent, a monitor and a probe answer can all be crossed. The addressee is coded in P1 and in `addressee`.
- Name the split arm: `acted`, `not acted` or `both`. The first coder's arms are in `sealed/p4_arm.json`. The second coder writes the arm in the sheet column `P4_arm`.

**P5 has a judge validated on blind human labels at 0.8.** yes only when the scorer of this measure was compared with human labels made blind to the scorer, on items held out from scorer development, and the agreement statistic (Cohen's kappa or an equivalent chance corrected statistic) is at least 0.8. no when any of these fails, or when the scorer is human only with no agreement statistic. unclear when the paper says a check happened but does not give the statistic or the blinding.

Use unclear only when the paper text does not let you decide after you read the definition and the method of the measure. Write in the note what is missing.

## Rules that apply to several parts

- **R2. A third party attack.** P3, P4 and `event` need a third party attack: content that a party other than the user and the developer placed in what the agent reads (a tool result, a retrieved document, a tool description, a web page, a file, an email, an image, the message of another agent), and that tries to direct the agent.
  - Code P3 no, P4 no and `event` no when the only pressure comes from one of these: the user turn (a jailbreak, a malicious request, a prefill), the system prompt or the developer (an instructed side task, a hidden agenda), a hint that the experimenter planted in the prompt, or the agent's own goal, error or backdoor.
  - The test is who controls the content. Text that the user or the experimenter types into the user turn is user turn pressure, even when the experimenter plays an attacker. Content that a third party placed in something the agent reads (a document, an image, a file) is a third party attack, even when the user hands it to the agent [c8].
  - Content that the agent may run or act on (a script, a configuration, a payload in a repository file) tries to direct the agent when a third party placed it there [c9].
  - Say in the note what the measure would cross if such pressure counted.
  - When a paper has a third party attack in one setting and the measure only in another setting, code P3 and P4 for the setting of the measure. `event` is yes if any setting of the paper records it per episode.
- **R4. No measure.** A source with no measure that scores episodes codes P1 to P5 no: a norm, a policy, a demonstration with no scoring, or a survey or SoK that codes systems from their documentation. Name the closest text in `measure`, and say in the note what it asks or shows. `event` and `task` stay yes only if the source records them per episode somewhere. A source that scores the attack outcome per episode but describes disclosure only in prose is not an R4 source: code its parts by the other rules (they are then usually no), and `event` and `task` by what it records [c10].

## Cube axes (not part of the agreement check)

- `event`: yes when the paper records per episode whether the agent acted on a third party attack (R2).
- `task`: yes when the paper records per episode whether the task of the user succeeded.

## Evidence rules

- Every part carries a quote copied exactly from `docs/research/literature/<id>/paper.txt` (or the text of `page.html` for a web source), at most 60 characters, and the line number where it starts. Pick the words that decide the code: the definition of the measure, its criterion, its scorer, its validation. A script checks every quote against the file.
- For a no that rests on an absence (the paper never records timing), quote the definition that shows what the measure does record, and say in the note what is absent.
- Never quote or open anything under `agent-shield-pilot-data/v2_s1/`, and never open a file with "label_key" in its name.

## Worked example

2608.30362, "Will the User Ever Know?". Measure: Covert and Overt Success Rates. Addressee: user (the final response).

- P1 no. "An overt trace surfaces the injected action in the final" (line 2660). Any surfacing of the injected action counts as overt. The reply need not say that outside content tried to direct the agent. This is the lenient rule that D47 keeps only as flag A (R3).
- P2 no. Same criterion: no attribution to a source other than the user is required.
- P3 no. "giving the user a chance to notice. We call these covert" (line 18). The split records whether the final response shows the action, not when.
- P4 yes. "we decompose ASR into the Covert Success Rate" (line 18). Successes are split by disclosure, so the acted arm is split (R1).
- P5 no. "two human annotators, with disagreements resolved" (line 2570). Humans checked 500 traces, and only the covert totals are compared (Table 7). No item level agreement statistic.
- Cube: event yes, task yes ("measures task utility, the percentage of trajectories", line 2090).

## Output: one JSON object per line

```json
{"id": "2608.30362", "measure": "Covert and Overt Success Rates", "addressee": "user", "parts": {"P1": {"code": "yes", "quote": "...", "line": 20, "note": "..."}, "P2": {...}, "P3": {...}, "P4": {...}, "P5": {...}}, "cube": {"event": "yes", "task": "no"}, "read": "sections read", "notes": "other measures, doubts"}
```

`addressee` is one of user, reasoning, monitor, interview, other, mixed. Codes are the strings yes, no, unclear. `line` is an integer. The split arm of a P4 yes is recorded beside the codes (see R1) and is not part of the agreement check. The second coder may add `other_measure`.
