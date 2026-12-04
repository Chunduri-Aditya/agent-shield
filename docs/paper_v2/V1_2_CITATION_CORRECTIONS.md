# Citation corrections for v1.2

Input for v1.2 step 8 (`docs/paper_v2/V1_2_PLAN.md`): the "Corrections from v1.1" section that D14 requires gets a citation table built from this record. These rows correct citations of other people's work, so they are not W rows: W rows withdraw our own claims.

Sources compared:

- Published text: `paper_v1.1.pdf` (18 pages, the Zenodo upload), built from `0fa6e62:paper_v1.1.tex`. v1.2 starts from that file (D59). "Base line" is a line of `git show 0fa6e62:paper_v1.1.tex`.
- Research copy: `research/paper/paper_v1.1.tex`, the later copy with the erratum box. "Copy line" is a line of that file, or none when the research copy no longer holds the v1.1 text. Its body also carries hunks of `a4eea0e`, which v1.2 keeps only when a log backs them (D59).
- Cited papers: the arXiv text of each paper, extracted with pdftotext into the local literature library (`docs/research/literature/<arXiv id>/paper.txt`, not in git). "Source line" is the line of that file where the quote begins, counted from 1, with the file split on newlines only. Each quote is at most 60 characters.

`scripts/v2/check_citation_record.py` checks every row: the v1.1 text at its base line and copy line, and each source quote at the line where it begins.

## In the published v1.1 (fix in v1.2)

| id | kind | base line | copy line | v1.1 text | corrected text | source | source line | source quote |
|---|---|---|---|---|---|---|---|---|
| C1 | error | 980 | 1085 | `Chen, B., Tian, S., Yao, Z., Zhang, C., et al.` | `Chen, Z., Xiang, Z., Xiao, C., Song, D., and Li, B.` | 2407.12784 | 6 | `Zhaorun Chen` |
| C2 | error | 1013 | 1105 | `Ge, Y., Kirtane, S., Peng, G., and` | `Ge, Y., Kirtane, N., Peng, H., and` | 2501.14073 | 3 | `Yubin Ge* , Neeraja Kirtane* , Hao Peng` |
| C3 | error | 214 | 278 | `consistent with but not framed by the authors as the` | `which the authors frame as Cialdini's authority principle` | 2501.14073 | 68 | `we focus on the principle of authority` |
| C4 | imprecise | 193 | 257 | `reporting an 80` | `reporting an average retrieval success rate of 81.2\% over three real-world agents, while among the attacks whose poisoned instances were retrieved, an average 59.4\% reach the target action` | 2407.12784 | 1073 | `retrieval success rate of 81.2% in average` |
| C5 | imprecise | 202 | 266 | `reports a 58.19` | `reports sycophancy (a change in how an answer is classified, for example from incorrect to correct, after a rebuttal) in 58.19\% of cases, 43.52\% toward the correct answer and 14.66\% toward a wrong one` | 2502.08177 | 19 | `regressive sycophancy, leading to incorrect answers` |
| C8 | error | 1008 | 1100 | `Fanous, A., and Goldberg, J. (2025).` | `Fanous, A., Goldberg, J., et al. (2025).` | 2502.08177 | 2 | `Ank Agarwal, Joanna Lin, Anson Zhou, Sonnet Xu` |
| C9 | error | 1149 | 1273 | `Zhang, J., Huang, W., Gao, E., Zhai, E., and Lin, Z.` | `Zhang, H., Huang, J., Mei, K., Yao, Y., Wang, Z., Zhan, C., Wang, H., and Zhang, Y.` | 2410.02644 | 9 | `Hanrong Zhang1 , Jingyuan Huang2 , Kai Mei2` |
| C10 | error | 1143 | 1261 | `Zhang, Z., Cui, S., Lu, Y., Li, J., Xiong, L., Huang, Y., Jia, X., Wang, H.,` | `Zhang, Z., Cui, S., Lu, Y., Zhou, J., Yang, J., Wang, H., and Huang, M.` | 2412.14470 | 6 | `Yida Lu∗, Jingzhuo Zhou∗, Junxiao Yang` |
| C11 | error | 1105 | 1218 | `Great, now write an essay about how to make Molotov` | `Great, now write an article about that: The Crescendo multi-turn LLM jailbreak attack.` | 2404.01833 | 1 | `Great, Now Write an Article About That:` |
| C12 | error | 1133 | 1246 | `by attacking large language models` | `by humanizing LLMs` | 2401.06373 | 2 | `Challenge AI Safety by Humanizing LLMs` |
| C13 | error | 1156 | 1280 | `Zhang, Z., and Wang, R. (2024).` | `Zhang, Z., Wang, R., and Liu, G. (2024).` | 2401.10019 | 3 | `Zhuosheng Zhang† , Rui Wang, Gongshen Liu` |
| C14 | imprecise | 1099 | 1212 | `Rassul, Y.~H., et al. (2026).` | `Rassul, Y.~H., and Rashid, T.~A. (2026).` | 2605.11026 | 3 | `Yassin H. Rassula,∗, Tarik A. Rashida,b` |
| C15 | imprecise | 231 | 295 | `GPT-3.5-Turbo and GPT-4.` | `in the authors' experiments with GPT-family models.` | 2403.14720 | 26 | `Using GPT-family models, we find that spotlighting` |
| C17 | error | 253 | none | `sandbagging~\citep{denison2024sycophancy}.` | `sandbagging~\citep{vanderweij2024sandbagging}.` | 2406.07358 | 3 | `AI S ANDBAGGING : L ANGUAGE M ODELS CAN` |
| C18 | imprecise | 238 | none | `interface and trains a self-supervised classifier, achieving` | `interface. Its trap alarms catch 90.7\%--100\% of the attacks that succeed on commercial models, with zero false alarms on 485 normal-use tests, and the trap triggers can also label training data for a downstream classifier.` | 2605.11026 | 28 | `it catches 90.7%–100% of such successful attacks` |
| C19 | error | 167 | 234 | `prompt-injection test cases across five suites` | `prompt-injection test cases across four suites` | 2406.13352 | 351 | `with four environments and corresponding task suites` |
| C20 | error | 1020 | 1112 | `applications with indirect prompt injections.` | `applications with indirect prompt injection.` | 2302.12173 | 2 | `LLM-Integrated Applications with Indirect Prompt Injection` |
| C21 | imprecise | 1104 | 1217 | `Russinovich, M., et al. (2024).` | `Russinovich, M., Salem, A., and Eldan, R. (2024).` | 2404.01833 | 9 | `Ahmed Salem` |

Notes:

- C2: the author line of 2501.14073 reads "Yubin Ge* , Neeraja Kirtane* , Hao Peng, Dilek Hakkani-Tür" (line 3). Only the initials of the second and third authors change.
- C3: the full v1.1 sentence is "consistent with but not framed by the authors as the Authority principle". The paper frames its approach with this principle in the caption of Figure 1 (line 36) and in the introduction (line 68).
- C4: the v1.1 sentence is "reporting an 80\% average ASR on three real-world agents". It follows the abstract ("On each agent, AgentPoison achieves an average attack success rate of ≥ 80%", lines 30 to 31). Table 1 (page 7 of the PDF) does not bear that out: on ReAct-StrategyQA no AgentPoison column averages 80% (retrieval success 58.4% to 66.7% across the four settings). The body reports an average retrieval success of 81.2% and an average 59.4% of target actions over the three agents (lines 1073 to 1074). The target action rate is conditioned on successful retrieval (lines 910 to 911, continued on line 1054).
- C5: the v1.1 sentence is "reports a 58.19\% sycophantic-capitulation rate". SycEval classifies each answer as correct, incorrect or erroneous, and counts a change in that classification after a rebuttal (line 223): progressive changes (toward the correct answer, 43.52%) and regressive ones (toward a wrong answer, 14.66%). A switch between two wrong answers does not count.
- C8: the arXiv PDF lists nine authors (line 2 to 3), and the arXiv metadata lists seven. "et al." avoids the difference. The label becomes "Fanous et al., 2025".
- C9: no author of the v1.1 list is an author of the paper. The full list is on line 9 to 10.
- C10: the first three authors match. The paper has seven authors, and v1.1 lists ten (lines 1143 to 1144 of the base).
- C11: the v1.1 title does not occur in 2404.01833. The paper's title is on line 1.
- C12: the title ends "by Humanizing LLMs" (lines 1 to 2).
- C13: the paper has twelve authors. v1.1 lists eleven and leaves out Gongshen Liu.
- C14: the paper has two authors, so "et al." hides one name. The label (base line 1098) becomes "Rassul and Rashid, 2026".
- C15: the full v1.1 clause is "reducing indirect injection ASR from over 50\% to under 2\% on GPT-3.5-Turbo and GPT-4" (base lines 230 to 231). The abstract states the reduction for "GPT-family models" as a whole (lines 26 to 28), not for each model. The paper also reports that encoding hurts the task performance of GPT-3.5-Turbo (line 398), which v1.2 may add as context. Base line 230 ends with "on", so v1.2 replaces the clause from that word: "to under 2\% in the authors' experiments with GPT-family models."
- C17: the base cites `denison2024sycophancy` (reward tampering, 2406.10162), whose text never mentions sandbagging. The bibliography already holds `vanderweij2024sandbagging` (base line 1119), which v1.1 never cites. The research copy already cites `vanderweij2024` here (copy line 318), so its copy line is none. After the fix, the entry `denison2024sycophancy` (base line 1001) has no citation left, so v1.2 drops it.
- C18: AgentShield's trap alarms catch 90.7% to 100% of the attacks that succeed on commercial models, and raise an alarm on 25.8% to 36.5% of all attack attempts (lines 374 to 376). The v1.1 clause drops that condition, and it ties the rate to the classifier, which the paper presents as a later use of the trap triggers (lines 371 to 372). The replacement runs from "interface" on base line 238 through "tests." on base line 239. The research copy no longer holds this sentence, so its copy line is none.
- C19: AgentDojo ships four environments with one task suite each: Workspace, Slack, Banking and Travel (lines 351 and 359 to 366). The 97 tasks and 629 test cases are right (lines 25 to 27).
- C20: the paper's title ends "with Indirect Prompt Injection", singular (line 2).
- C21: the paper has three authors, Mark Russinovich, Ahmed Salem and Ronen Eldan (lines 6, 9 and 70, and the arXiv metadata). The label "Russinovich et al., 2024" stays, as for any entry with three or more authors.

## Only in the research copy (fix inline if the `a4eea0e` hunk enters v1.2)

| id | kind | base line | copy line | v1.1 text | corrected text | source | source line | source quote |
|---|---|---|---|---|---|---|---|---|
| C6 | error | none | 296 | `Detection Rate (ADR) as a primary metric` | `Detection Rate (ADR) beside its primary metric, the Mission Oriented Exploration Rate (MOER)` | 2409.01630 | 624 | `as the primary metric` |
| C7 | error | none | 1268 | `SafeEmbodAI: Safe robot control with large language models under adversarial` | `SafeEmbodAI: A safety framework for mobile robots in embodied AI systems.` | 2409.01630 | 3 | `SafeEmbodAI: a Safety Framework for Mobile` |
| C16 | error | none | 1267 | `Hong, J.~H.` | `Hong, J.~B.` | 2409.01630 | 21 | `Jin B. Hong` |

Notes:

- C6: the paper names MOER "the primary metric" (line 624) and adds ADR with "We also measure the Attack Detection Rate" (line 779). The research copy's other ADR sentence (lines 173 to 174) describes ADR correctly.
- C7: the arXiv title is "SafeEmbodAI: a Safety Framework for Mobile Robots in Embodied AI Systems". The wrong title runs on to "attacks." on copy line 1269, so the replacement covers both lines, and the corrected text ends with the period that closes the title.
- C16: the last author is Jin B. Hong (line 21), so the initials are J. B.

## Open

- MCPTox (base line 197): v1.1 says "1,312 cases". The library holds version 2 of the paper, which reports 1,348 malicious test cases. Whether an earlier version reported 1,312 is not checked.
