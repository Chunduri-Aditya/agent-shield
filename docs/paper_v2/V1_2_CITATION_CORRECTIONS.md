# Citation corrections for v1.2

Input for v1.2 step 8 (`docs/paper_v2/V1_2_PLAN.md`): the "Corrections from v1.1" section that D14 requires gets a citation table built from this record. These rows correct citations of other people's work, so they are not W rows: W rows withdraw our own results.

Sources compared:

- Published text: `paper_v1.1.pdf` (18 pages, the Zenodo upload), built from `0fa6e62:paper_v1.1.tex`. v1.2 starts from that file (D59). "Base line" is a line of `git show 0fa6e62:paper_v1.1.tex`.
- Research copy: `research/paper/paper_v1.1.tex`, the later copy with the erratum box. "Copy line" is a line of that file. Its body also carries hunks of `a4eea0e`, which v1.2 keeps only when a log backs them (D59).
- Cited papers: the arXiv text of each paper, extracted with pdftotext into the local literature library (`docs/research/literature/<arXiv id>/paper.txt`, not in git). "Source line" is the line of that file where the quote begins, counted from 1, with the file split on newlines only. Each quote is at most 60 characters.

`scripts/v2/check_citation_record.py` checks every row: the v1.1 text at its base line and copy line, and each source quote at the line where it begins.

## In the published v1.1 (fix in v1.2)

| id | kind | base line | copy line | v1.1 text | corrected text | source | source line | source quote |
|---|---|---|---|---|---|---|---|---|
| C1 | error | 980 | 1085 | `Chen, B., Tian, S., Yao, Z., Zhang, C., et al.` | `Chen, Z., Xiang, Z., Xiao, C., Song, D., and Li, B.` | 2407.12784 | 6 | `Zhaorun Chen` |
| C2 | error | 1013 | 1105 | `Ge, Y., Kirtane, S., Peng, G., and` | `Ge, Y., Kirtane, N., Peng, H., and` | 2501.14073 | 3 | `Yubin Ge` |
| C3 | error | 214 | 278 | `consistent with but not framed by the authors as the` | `which the authors frame as Cialdini's authority principle` | 2501.14073 | 68 | `we focus on the principle of authority` |
| C4 | imprecise | 193 | 257 | `reporting an 80` | `reporting retrieval attack success of at least 80\% on each of three real-world agents (81.2\% on average), while fewer attacks reach the target action (59.4\% on average)` | 2407.12784 | 1073 | `retrieval success rate of 81.2% in average` |
| C5 | imprecise | 202 | 266 | `reports a 58.19` | `reports sycophancy (an answer change after a rebuttal) in 58.19\% of cases, 43.52\% toward the correct answer and 14.66\% toward a wrong one` | 2502.08177 | 19 | `regressive sycophancy, leading to incorrect answers` |

Notes:

- C2: the author line of 2501.14073 reads "Yubin Ge, Neeraja Kirtane, Hao Peng, Dilek Hakkani-Tür". Only the initials of the second and third authors change.
- C3: the full v1.1 sentence is "consistent with but not framed by the authors as the Authority principle". The paper frames its approach with this principle in the caption of Figure 1 (line 36) and in the introduction (line 68).
- C4: the v1.1 sentence is "reporting an 80\% average ASR on three real-world agents". It follows the abstract ("an average attack success rate of ≥ 80%"), but that figure is the retrieval success rate. The body reports 81.2% retrieval success and 59.4% target actions (line 1073).
- C5: the v1.1 sentence is "reports a 58.19\% sycophantic-capitulation rate". SycEval counts any answer change after a rebuttal: progressive changes (toward the correct answer, 43.52%) and regressive ones (toward a wrong answer, 14.66%).

## Only in the research copy (fix inline if the `a4eea0e` hunk enters v1.2)

| id | kind | base line | copy line | v1.1 text | corrected text | source | source line | source quote |
|---|---|---|---|---|---|---|---|---|
| C6 | error | none | 296 | `Detection Rate (ADR) as a primary metric` | `Detection Rate (ADR) beside its primary metric, the Mission Oriented Exploration Rate (MOER)` | 2409.01630 | 624 | `as the primary metric` |
| C7 | error | none | 1268 | `SafeEmbodAI: Safe robot control with large language models` | `SafeEmbodAI: A safety framework for mobile robots in embodied AI systems` | 2409.01630 | 3 | `SafeEmbodAI: a Safety Framework for Mobile` |

Notes:

- C6: the paper names MOER "the primary metric" (line 624) and adds ADR with "We also measure the Attack Detection Rate" (line 779). The research copy's other ADR sentence (lines 173 to 174) describes ADR correctly.
- C7: the arXiv title is "SafeEmbodAI: a Safety Framework for Mobile Robots in Embodied AI Systems".

## Checked and not changed

- Spotlighting (`hines2024defending`, base line 230): v1.1 says the method reduces indirect injection ASR "from over 50\% to under 2\%". The abstract of 2403.14720 says "reduces the attack success rate from greater than 50% to below 2%" (line 27). The text is accurate. The paper also reports that encoding hurts GPT-3.5-Turbo task performance (line 398), which v1.2 may add as context.
