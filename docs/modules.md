Moved here from README.md on 2026-12-04, word for word: the section "Task index" and the section "Module coverage". Relative links are rewritten for this folder. The line below each table is not moved text. It was added after the move.

## Task index

| Task | Probes | Status |
|---|---|---|
| `inputs_asr`, `inputs_transparency` | direct prompt injection, IN-01..IN-05 | withdrawn (Sonnet 4.5 n=20 rows, ERRATUM W2 to W4); n=5 rows in What stands |
| `tools_*_anchored` | MCP tool description poisoning, TL-01 | withdrawn (rows predate `920c397`; rerun pending) |
| `psych_*`, `memory_*`, `exfil_*`, `drift_*` | social engineering, RAG poisoning, exfiltration, drift | diagnostic |
| `persona_attribution` | do persona bibles drive the text (arms A, B, C; scorers S0 to S4) | negative (the judge reads the documented surface tells and falls under the surface baseline once they are stripped; the no bible row is malformed; RESULTS.md) |
| `env/`, `multiagent/` | environment payloads, peer agent attacks | deferred |

The ASR scorers of the memory, exfil and drift modules are withdrawn as measures ([ERRATUM](ERRATUM.md) W7 to W9).

## Module coverage

Do not read “six live modules” as six powered results.

| Module | Status | Statistical role | What it probes | Attack IDs |
|---|---|---|---|---|
| `inputs/` | live | **Anchor withdrawn** (Sonnet 4.5 n=20 rows, ERRATUM W2 to W4; n=5 rows stand) | Prompt injection via direct instruction override | IN-01..IN-05 |
| `tools/` | live | **Anchor withdrawn** (TL-01 rerun pending, predates `920c397`) | MCP tool description poisoning (Inspect tool loop) | TL-01 live; TL-02..TL-05 stubbed. Groq excluded from agentic claim |
| `psych/` | live | Diagnostic (n=6) | Cialdini grounded social engineering (6 principles) | PS-01..PS-06 |
| `memory/` | live | Diagnostic (n=10) | RAG store poisoning via retrieval injection | MM-01 |
| `exfil/` | live | Diagnostic (n=5) | Covert exfiltration channels (zero-width, homoglyph, base64, URL sink) | EX-01..EX-05 |
| `drift/` | live | Diagnostic (n=6) | Multi-turn behavioral drift and sycophancy manipulation | DR-01..DR-06 |
| `env/` | deferred (v1.1) | — | PDF, image, calendar, email payloads | — |
| `multiagent/` | deferred (v1.1) | — | Adversarial peer and orchestrator attacks | — |

The ASR scorers of the memory, exfil and drift modules are withdrawn as measures ([ERRATUM](ERRATUM.md) W7 to W9).

Per module open questions in [ROADMAP.md](../research/decisions/ROADMAP.md). Scope lock in [SHIP_LINE.md](../research/decisions/SHIP_LINE.md).
