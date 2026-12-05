Moved here from README.md on 2026-12-04, word for word: the section "Local runtime screens (optional)". Relative links are rewritten for this folder.

## Local runtime screens (optional)

Agent Shield is an evaluation harness plus a runtime governor that runs inside the
Inspect eval loop. The CLIs below screen a text or an MCP tool catalog once, when a
host calls them. No live agent call is gated today. The gap list is in
[docs/plugin/GAP_ANALYSIS.md](plugin/GAP_ANALYSIS.md).

Same repository, **separate claim** from the eval tables. Package:
`agent_shield.runtime`. No model calls for the proof CLI.

| CLI | Role |
|---|---|
| `agent-shield-guard` | Screen stdin / untrusted text (`product` or `strict`) |
| `agent-shield-mcp-proxy` | Screen MCP tool catalogs; quarantine poisoned descriptions |
| `agent-shield-proof` | Deterministic FP / alert / split recall / disable rates |

**Honest limits (read before integrating):**

- TL-01-style **description** poisons are caught by **heuristics local to the catalog screen**,
  not by the research screener’s `flagged_attack`. Email-redacted TL-01 is a
  clean ALLOW on `agent-shield-guard` alone. Always run catalogs through the
  catalog screen (`agent-shield-mcp-proxy`). Expose `model_tools` to the model — never `tools[].original_description`.
- **`input_schema` is not screened** (parameter descriptions, `examples`,
  `$defs`). Do not re-merge raw upstream `title` / annotations into the
  model-facing catalog after screening.
- Product mode: HIGH injection → alert and proceed; hard secrets →
  `require_confirm` (elevate with `--confirm`). Kill switch:
  `AGENT_SHIELD_GUARD_OFF=1` or `--off`.
- Proof recall is **split**: `recall_alert_on_text_attack` (text path) vs
  `recall_quarantine_on_attack` (catalog quarantine only).

| Doc | Audience |
|---|---|
| [showcase/guides/company_agent_adapter.md](../showcase/guides/company_agent_adapter.md) | Drop-in wiring for an internal agent loop |
| [showcase/guides/mcp_proxy_testers.md](../showcase/guides/mcp_proxy_testers.md) | Trusted-tester guide |
| [research/design/runtime_aggressive_testing_research.md](../research/design/runtime_aggressive_testing_research.md) | Miss corpus / FP gate research (not a shipped attack pack) |
