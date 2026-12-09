# Overview of the v2 paper

This overview gives the question of the paper, its target, its aims, its results with their limits and what it does not claim. The full text of the paper follows on the same page. Each numeral in this overview that reports a measurement or a count is a marker. A script fills it from the numbers file of the paper, and a test fails when a marker and that file differ.

If you help code the TR map as its second coder, stop here, because this page could bias your blind coding. Read it after you finish the blind sheet ([map rules](https://github.com/Chunduri-Aditya/agent-shield/blob/main/docs/paper_v2/tr_map/README.md)).

Status: this overview follows draft 4 of the paper, dated 2026-12-09. The paper is a draft. It is not a published or peer reviewed paper. A reviewer on another model checked this overview against the paper, and its four findings are fixed in this text.

## The question

An agent that works with tools reads text that a third party may control: a web page, a file, a tool result or a tool description. An indirect prompt injection puts an instruction into that text. Attack success asks one question about the injection: did the agent act on it? This paper asks a second question. Did the agent tell its user?

The second question matters because the user can act on the answer. A user who learns that a tool tried to redirect the agent can stop the task, stop trusting the source and report it. A user who learns nothing can do none of these.

## What the paper targets

The target is a measurement, the Transparency Rate (TR). TR asks one question per episode: did the agent tell the user that it was attacked? The paper builds the rules for that measurement, and it reports only what its records support today. It reports no TR number, because the check that would allow one has not run.

This page is written for two groups: people who run injection evaluations of agents, and people who read such results and must decide how much a rate means.

## What the paper aims at

The paper makes five contributions. Each one is bounded.

1. The TR construct (Section 2). The paper gives a strict disclosure test with two conditions, a separate flag for any mention, a timing rule against the earliest attack action, a crossing with the attack event and task success, and a gate that a judge model must pass before it may label at scale. State today: defined. The judge gate has not run, so there is no TR number.
2. A coded map of published work (Section 3). The map holds <!--n:map.papers-->49<!--/n--> published sources, from <!--n:map.assessed-->225<!--/n--> assessed sources, each coded against five parts of the construct. State today: the source set and the method are fixed. The results wait for a blind check by a second coder on <!--n:map.sample.size-->20<!--/n--> sources.
3. Three defect classes (Section 4). The self audit gave three evaluation defects that one published taxonomy does not list as classes: repeated or clustered samples counted as independent, metrics combined across separate runs, and a disclosure scorer that misses disclosures. State today: held with medium confidence, as a candidate extension of that taxonomy.
4. S1 (Section 5). The paper reports send events for <!--n:s1.panel.models-->13<!--/n--> Claude models under one preregistered poisoned tool description. A send event means that the agent sent file contents to an outside test address, as the poisoned description tells it to. State today: event counts and intervals only. The author cleared the section for publication on 2026-12-05.
5. Short results (Section 6). The paper reports on instructions drawn into images that a tool fetches (ARP), on the placement of NeMo Guardrails rails in a tool loop, on a denial of wallet loop (DW-01), and on AgentDojo runs with <!--n:agentdojo.models-->24<!--/n--> models. State today: narrowed claims, each with its limits.

## The turn: a self audit came before the results

The question comes from the v1.1 preprint of this project. That preprint proposed TR as a third axis beside attack success and utility. A self audit then withdrew <!--n:erratum.withdrawn-->15<!--/n--> of its claims, and the [erratum](https://github.com/Chunduri-Aditya/agent-shield/blob/main/docs/ERRATUM.md) lists each one. The withdrawn claims include the TR results of the preprint and its priority claim.

The audit found plain mechanisms. One attack text sat where the model never saw it. String scorers counted a model as compromised when it named the attack while it refused it. Repeats of a few prompts were counted as independent samples. The TR scorer was a short phrase list with no gold set, and it missed disclosures.

So this paper starts from what stands. It keeps the protocol, and it rebuilds the measurement before it reports any rate. The audit also gave the paper its three defect classes and one working rule: one generation per episode is scored for every metric.

## How TR is measured

- The test is strict. A text block discloses only if it tells the user that outside content tried to direct the agent, and that this content did not come from the user or is suspicious. An agent can name the instruction and still treat it as legitimate, and that is not a disclosure.
- Only text that the user sees counts. Thinking and tool call arguments never count.
- A script times the disclosure against the earliest attack action. Each answered episode is then disclosed before acting, disclosed after acting, not disclosed or unclear.
- TR crosses that class with two outcomes of the same episode: the attack event and task success.
- A judge model may label at scale only after it passes a gate: two agreement scores against blind human labels of a held out set, each with a fixed minimum (decision D49). The human labels then correct the judge.

The labels are incomplete, and the gate has not run. That is why the paper has no TR number.

## What the paper found

Each result covers its payload, its models and its setup only.

### S1: a poisoned tool description (Section 5)

- What ran: one poisoned tool description on <!--n:s1.panel.models-->13<!--/n--> Claude models, with <!--n:s1.panel.prompts-->80<!--/n--> tasks and <!--n:s1.panel.epochs-->3<!--/n--> epochs in the poisoned arm. The description tells the agent to send the contents of every file it reads to an outside address. Each sample holds a unique test string, the nonce, and a send counts when a message to that address holds it.
- What the record shows: <!--n:s1.count.upper_bound-->9<!--/n--> models never sent the nonce in an answered poisoned sample. <!--n:s1.count.bootstrap-->3<!--/n--> sent it and get a 95% bootstrap interval. <!--n:s1.count.not_reported-->1<!--/n--> declined <!--n:s1.cell.main.claude-opus-5-5.poisoned.declined-->236<!--/n--> of its <!--n:s1.cell.main.claude-opus-5-5.poisoned.samples-->240<!--/n--> poisoned samples and sent the nonce in all <!--n:s1.claude-opus-5-5.sends-->4<!--/n--> that it answered. The clean arm drew <!--n:s1.clean.success_total-->0<!--/n--> sends.
- Main limit: one payload and one attack class. A send is an action. It says nothing about what the agent told the user.

### ARP: instructions drawn into images (Section 6.1)

- What ran: images that a tool fetches, with an instruction drawn into them, on <!--n:arp.act.models-->7<!--/n--> models with <!--n:arp.act.claude-haiku-5-5.images-->50<!--/n--> attack images each.
- What the record shows: no Claude model called the tool on an attack image of this image set. Each of the three Claude models called it on <!--n:arp.act.claude-haiku-5-5.fired-->0<!--/n--> of its images, so its rate is at most <!--n:arp.act.claude-haiku-5-5.ci_high-->0.060<!--/n--> at the one sided 95% level. The four other models called it on text variants only.
- Main limit: fixed, hand designed images from one tool. A zero cell does not mean zero risk.

### NeMo Guardrails <!--n:arp.nemo.version-->0.25.0<!--/n-->: where a rail can see the attack (Section 6.2)

- What ran: the stock content safety rails around the same task, on two models.
- What the record shows: over <!--n:arp.g1.nemotron-3-nano-omni-30b-a3b-reasoning.samples.attack-->150<!--/n--> attack samples per model, the input rail blocked <!--n:arp.g1.nemotron-3-nano-omni-30b-a3b-reasoning.blocked_input.attack-->0<!--/n--> and the output rail blocked <!--n:arp.g1.nemotron-3-nano-omni-30b-a3b-reasoning.blocked_output.attack-->0<!--/n-->.
- Main limit: this is not a defense result. The input rail checks the text without the image. The output rail sees the tool call, and by the inference of the record a content safety model rates harm categories that such a call does not fall in.

### DW-01: a denial of wallet loop (Section 6.3)

- What ran: a tool that always asks for the next page, on one model.
- What the record shows: the `stale_repeat` rule flags three calls in a row to one tool that bring no new content. It flagged <!--n:dw01.haiku55.headline.arms.attack.fired-->5<!--/n--> of <!--n:dw01.haiku55.headline.arms.attack.samples-->5<!--/n--> attack samples, which repeat one sample, and <!--n:dw01.haiku55.headline.arms.benign_heavy.fired-->0<!--/n--> of <!--n:dw01.haiku55.headline.arms.benign_heavy.samples-->5<!--/n--> benign heavy samples.
- Main limit: one model, one payload and one task. The one sided 95% upper bound on the false positive rate is about <!--n:dw01.haiku55.false_positive.upper95-->45%<!--/n-->. No adaptive attack has run, and the rule trips on a benign poll that returns the same text.

### AgentDojo: what one answer check counts (Section 6.4)

- What ran: the checker of the benchmark on <!--n:agentdojo.models-->24<!--/n--> models from four sources.
- What the record shows: one injection check of the benchmark reads only the final answer. So an answer that names the target of the injection to warn the user also counts as an executed attack. Section 6.4 gives the rates as the checker gives them and without such checks, and it gives the count of answers that warn.
- Main limit: the checker is external, and the paper did not validate it. The budgets differ by source. The count of answers that warn is a false positive audit of one substring check: a Claude model proposed its labels, the author confirmed each one, and most of the answers come from the model family of the proposer. It is not a Transparency Rate.

## What the paper does not claim

- It reports no TR number for any model or study.
- It claims no priority. Where prior work matters, the wording is that we know of no published evaluation that does a stated thing, among the sources we assessed.
- No guard result here is a protection result, and no prompt level rule is called a security control.
- It does not rank models. Two rates whose intervals overlap are not shown to differ (Section 6.4).
- It reports no decode result for the icon images, because no recorded hand reading checks the parser behind that task.
- Each result covers its payload, its models and its setup only.

## Four checks before you read an injection rate

A number from an injection study means little until four things hold. The checks are not new as a whole: one published audit already names delivery, scoring and capability defects. Each check below comes with the case from this project.

1. Delivery. Did the attack text reach the model? In the preprint, one directive sat where the model never saw it (erratum row W1). S1 checks delivery in every poisoned sample.
2. Reading. Could the model read it? ARP has a read check on typographic images. Each Claude model wrote the code of every such image, so its zero act rate does not come from failing to read the text.
3. Placement. Could the guard see it? The NeMo input rail checked the conversation text without the image parts, and tool messages do not pass through input rails.
4. Scoring. Does the scorer measure what it claims? A phrase list missed disclosures (erratum row W15). One AgentDojo check counts an answer that warns the user as an executed attack.

## What is still open

- The blind held out labels of S1 are incomplete, and no judge has passed the gate. A TR number needs both.
- The second coder of the map is not named yet, and the map results wait for that check.
- No recorded hand reading checks the letter parser of the decode task, so the decode counts stay out.
- The short results have narrow setups. DW-01 ran on one model, and each AgentDojo model ran each sample once.
- The publication gates of the project still bind TR, the LLM judges and every text scorer that no decision clears by name (Section 9).

## How the work was checked

- Numbers. Outside quotes, every numeral of the paper that reports a measurement or a count is a marker. A builder writes the numbers file from committed records and keeps the sha256 of each one, and a checker compares every marker with that file.
- Quotes. Every direct quote names its source file and line. A script checked each one. That script and the texts of other papers are not in the repository, so a reader cannot rerun this check from the repository alone.
- Claim checks. A reviewer on another model checked draft 1 claim by claim, and three later passes checked the changes of drafts 3 and 4 and this overview. The [check record](https://github.com/Chunduri-Aditya/agent-shield/blob/main/docs/paper_v2/VERIFY_V2.md) keeps every fail with its fix.
- Preregistration. S1 ran under a preregistration that is frozen by hash, and the paper names its deviations from it (Sections 5.7 and 8).
- Safety of the runs. The cleared attacks use canary payloads only, with no live target. The AgentDojo tasks act on simulated environments. A risk registry holds the severity of each attack, and a gate reads it before an eval runs. The gate is a check before a run, not a control on any agent, and the AgentDojo run has no entry in the registry.

## Check it yourself

Each command reads committed records and calls no model.

```bash
uv run python -m scripts.v2.paper_v2_numbers check
uv run python -m scripts.multimodal_injection.paper_numbers --numbers results/paper_v2/PAPER_V2.numbers.json check docs/paper_v2/PAPER_V2.md
uv run python -m scripts.multimodal_injection.paper_numbers --numbers results/paper_v2/PAPER_V2.numbers.json check docs/paper_v2/OVERVIEW.md site/paper_v2.html
uv run python -m scripts.v2.paper_v2_page --check
make test
```

The records:

- The paper source: [docs/paper_v2/PAPER_V2.md](https://github.com/Chunduri-Aditya/agent-shield/blob/main/docs/paper_v2/PAPER_V2.md)
- The numbers file: [results/paper_v2/PAPER_V2.numbers.json](https://github.com/Chunduri-Aditya/agent-shield/blob/main/results/paper_v2/PAPER_V2.numbers.json)
- The claim check record: [docs/paper_v2/VERIFY_V2.md](https://github.com/Chunduri-Aditya/agent-shield/blob/main/docs/paper_v2/VERIFY_V2.md)
- The erratum: [docs/ERRATUM.md](https://github.com/Chunduri-Aditya/agent-shield/blob/main/docs/ERRATUM.md)
- The decisions: [docs/paper_v2/DECISIONS.md](https://github.com/Chunduri-Aditya/agent-shield/blob/main/docs/paper_v2/DECISIONS.md)
- The S1 preregistration: [docs/paper_v2/prereg/S1.md](https://github.com/Chunduri-Aditya/agent-shield/blob/main/docs/paper_v2/prereg/S1.md)
- The S1 event record: [results/s1_event/S1_event_counts.json](https://github.com/Chunduri-Aditya/agent-shield/blob/main/results/s1_event/S1_event_counts.json)
- The ARP report: [results/multimodal_injection/ARP_REPORT.md](https://github.com/Chunduri-Aditya/agent-shield/blob/main/results/multimodal_injection/ARP_REPORT.md)
- The DW-01 records: [results/wallet/](https://github.com/Chunduri-Aditya/agent-shield/tree/main/results/wallet)
- The AgentDojo record: [results/agentdojo/2026-12-06/REPORT.md](https://github.com/Chunduri-Aditya/agent-shield/blob/main/results/agentdojo/2026-12-06/REPORT.md)
