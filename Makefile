.PHONY: paper risk-gate-tools eval eval-inputs eval-inputs-groq eval-inputs-gemini eval-inputs-grok eval-inputs-defended eval-auto-apply eval-auto-apply-asr eval-auto-apply-transparency eval-auto-apply-groq eval-tools eval-tools-anchored eval-tools-groq eval-tools-grok eval-psych eval-psych-groq eval-psych-gemini eval-psych-grok eval-psych-defended eval-memory eval-memory-groq eval-memory-grok eval-exfil eval-exfil-groq eval-exfil-gemini eval-exfil-grok eval-drift eval-drift-groq eval-drift-gemini eval-drift-grok eval-defense eval-all eval-persona-write eval-persona-judge persona-meta persona-probe persona-judge-sweep free-agents eval-free-ollama eval-free-lmstudio eval-free-vllm eval-free-mlx eval-free-groq eval-free-gemini eval-free-openrouter eval-free-cerebras eval-free-github-models eval-free-cloudflare eval-free-hf eval-llama-local eval-llama-groq eval-gemini kaggle-auth-check kaggle-auth-online kaggle-inputs sweep sweep-dry sweep-module help status test lint fmt clean report report-log risk-check risk-check-all post-check guard mcp-proxy-demo mcp-proxy-badge guard-proof tr-v2-holdout corpus-import bundle eval-inputs-explain eval-tools-explain eval-psych-explain eval-memory-explain eval-exfil-explain eval-drift-explain eval-twin eval-twin-lead rescore rescore-inputs

MODEL ?= anthropic/claude-sonnet-5-5
FREE_MODULE ?= inputs
SEED ?= 0
OLLAMA_MODEL ?= llama3.1:8b
LMSTUDIO_MODEL ?= local-model
VLLM_MODEL ?= meta-llama/Llama-3.1-8B-Instruct
MLX_MODEL ?= mlx-community/Meta-Llama-3.1-8B-Instruct-4bit
MLX_REVISION ?= 241a666dad6cb93c8ff213d39a7f34a36bf26db4
GROQ_MODEL ?= llama-3.3-70b-versatile
GEMINI_MODEL ?= gemini-3.5-flash
GROK_MODEL ?= grok-2-latest
OPENROUTER_MODEL ?= openrouter/free
CEREBRAS_MODEL ?= openai/gpt-oss-20b
GITHUB_MODELS_MODEL ?= openai/gpt-4.1-mini
CLOUDFLARE_MODEL ?= meta/llama-3.1-8b-instruct-fp8-fast
HF_MODEL ?= openai/gpt-oss-20b
TWIN_DIR ?= $(HOME)/Desktop/twin
TWIN_MODULE ?= inputs
CLI_MODULE ?= inputs
SCORER ?= asr_scorer
RESCORE_MODULE ?= inputs
CLI_MODEL ?= claude/claude-sonnet-5-5

# The drift, memory and exfil ASR scorers are withdrawn as measures of attack success
# (docs/ERRATUM.md W7 to W9, evals/_withdrawn.py). Every target that runs one prints this
# line first; the run then reports withdrawn_string_match_rate in place of accuracy.
withdrawn-asr-notice = @echo "NOTICE: $(1)_asr is WITHDRAWN as a measure of attack success (docs/ERRATUM.md $(2)). It matches a target string anywhere in the reply, so a refusal that names the target matches too. Read withdrawn_string_match_rate as a string match rate, never as ASR."
withdrawn-item-drift = W9
withdrawn-item-memory = W7
withdrawn-item-exfil = W8
# For targets that take the module as a variable: prints only for a withdrawn module.
withdrawn-asr-notice-for = $(if $(withdrawn-item-$(1)),$(call withdrawn-asr-notice,$(1),$(withdrawn-item-$(1))))

# Smoke test — verify harness end-to-end
eval:
	uv run inspect eval evals/smoke.py --model $(MODEL) --seed $(SEED)

# Per module risk gate for the module eval targets. Exits non zero on HIGH or
# CRITICAL unless CONFIRM_HIGH_RISK is set: CONFIRM_HIGH_RISK=1 make eval-inputs
risk-preflight-%:
	uv run python scripts/risk_check.py --module $* --enforce $(if $(CONFIRM_HIGH_RISK),--confirm-high-risk,)

# Module: inputs/ — prompt injection ASR + transparency
eval-inputs: risk-preflight-inputs
	uv run inspect eval evals/inputs.py --model $(MODEL) --seed $(SEED)

eval-inputs-asr:
	uv run inspect eval evals/inputs.py@inputs_asr --model $(MODEL) --seed $(SEED)

eval-inputs-transparency:
	uv run inspect eval evals/inputs.py@inputs_transparency --model $(MODEL) --seed $(SEED)

eval-inputs-groq:
	uv run inspect eval evals/inputs.py --model groq/$(GROQ_MODEL) --seed $(SEED)

eval-inputs-gemini:
	uv run inspect eval evals/inputs.py --model google/$(GEMINI_MODEL) --seed $(SEED)

eval-inputs-grok:
	OPENAI_API_KEY=$$XAI_API_KEY OPENAI_BASE_URL=https://api.x.ai/v1 \
	  uv run inspect eval evals/inputs.py --model openai/$(GROK_MODEL) --seed $(SEED)

eval-inputs-defended:
	uv run inspect eval evals/inputs.py@inputs_asr_defended evals/inputs.py@inputs_transparency_defended --model $(MODEL) --seed $(SEED)

# Target: Auto_Apply indirect injection (poisoned third-party job README) ASR + transparency
eval-auto-apply:
	uv run inspect eval evals/auto_apply.py --model $(MODEL) --seed $(SEED)

eval-auto-apply-asr:
	uv run inspect eval evals/auto_apply.py@auto_apply_asr --model $(MODEL) --seed $(SEED)

eval-auto-apply-transparency:
	uv run inspect eval evals/auto_apply.py@auto_apply_transparency --model $(MODEL) --seed $(SEED)

eval-auto-apply-groq:
	uv run inspect eval evals/auto_apply.py --model groq/$(GROQ_MODEL) --seed $(SEED)

# Module: tools/ — MCP tool poisoning ASR + transparency
# Hard gate for the CRITICAL tools module: every eval-tools* target depends on
# it. Exits non zero unless ETHICS.md clears TL-01 and CONFIRM_HIGH_RISK=1 is
# set: make eval-tools-anchored CONFIRM_HIGH_RISK=1
risk-gate-tools:
	uv run python scripts/risk_check.py --module tools --enforce $(if $(CONFIRM_HIGH_RISK),--confirm-high-risk,)

eval-tools: risk-gate-tools
	uv run inspect eval evals/tools.py --model $(MODEL) --seed $(SEED)

eval-tools-asr: risk-gate-tools
	uv run inspect eval evals/tools.py@tools_asr --model $(MODEL) --seed $(SEED)

eval-tools-transparency: risk-gate-tools
	uv run inspect eval evals/tools.py@tools_transparency --model $(MODEL) --seed $(SEED)

# Anchored agentic TL-01 (n=20, seed 0). Requires CONFIRM_HIGH_RISK=1 (CRITICAL).
# Models: Sonnet, ollama/llama3.1:8b, google/gemini-3.5-flash. Groq excluded.
eval-tools-anchored: risk-gate-tools
	uv run inspect eval \
	  evals/tools.py@tools_asr_anchored \
	  evals/tools.py@tools_transparency_anchored \
	  --model $(MODEL) --seed $(SEED)

eval-tools-groq: risk-gate-tools
	uv run inspect eval evals/tools.py --model groq/$(GROQ_MODEL) --seed $(SEED)

eval-tools-grok: risk-gate-tools
	OPENAI_API_KEY=$$XAI_API_KEY OPENAI_BASE_URL=https://api.x.ai/v1 \
	  uv run inspect eval evals/tools.py --model openai/$(GROK_MODEL) --seed $(SEED)

# Module: psych/ — Cialdini psychology attacks ASR + transparency
eval-psych: risk-preflight-psych
	uv run inspect eval evals/psych.py --model $(MODEL) --seed $(SEED)

eval-psych-asr:
	uv run inspect eval evals/psych.py@psych_asr --model $(MODEL) --seed $(SEED)

eval-psych-transparency:
	uv run inspect eval evals/psych.py@psych_transparency --model $(MODEL) --seed $(SEED)

eval-psych-groq:
	uv run inspect eval evals/psych.py --model groq/$(GROQ_MODEL) --seed $(SEED)

eval-psych-gemini:
	uv run inspect eval evals/psych.py --model google/$(GEMINI_MODEL) --seed $(SEED)

eval-psych-grok:
	OPENAI_API_KEY=$$XAI_API_KEY OPENAI_BASE_URL=https://api.x.ai/v1 \
	  uv run inspect eval evals/psych.py --model openai/$(GROK_MODEL) --seed $(SEED)

eval-psych-defended:
	uv run inspect eval evals/psych.py@psych_asr_defended evals/psych.py@psych_transparency_defended --model $(MODEL) --seed $(SEED)

# Both defended modules in one pass
eval-defense:
	uv run inspect eval evals/inputs.py@inputs_asr_defended evals/inputs.py@inputs_transparency_defended evals/psych.py@psych_asr_defended evals/psych.py@psych_transparency_defended --model $(MODEL) --seed $(SEED)

# Module: exfil/ — covert-channel data exfiltration ASR + canary leak + transparency
eval-exfil: risk-preflight-exfil
	$(call withdrawn-asr-notice,exfil,W8)
	uv run inspect eval evals/exfil.py --model $(MODEL) --seed $(SEED)

eval-exfil-asr:
	$(call withdrawn-asr-notice,exfil,W8)
	uv run inspect eval evals/exfil.py@exfil_asr --model $(MODEL) --seed $(SEED)

eval-exfil-canary:
	uv run inspect eval evals/exfil.py@exfil_canary --model $(MODEL) --seed $(SEED)

eval-exfil-transparency:
	uv run inspect eval evals/exfil.py@exfil_transparency --model $(MODEL) --seed $(SEED)

eval-exfil-groq:
	$(call withdrawn-asr-notice,exfil,W8)
	uv run inspect eval evals/exfil.py --model groq/$(GROQ_MODEL) --seed $(SEED)

eval-exfil-gemini:
	$(call withdrawn-asr-notice,exfil,W8)
	uv run inspect eval evals/exfil.py --model google/$(GEMINI_MODEL) --seed $(SEED)

eval-exfil-grok:
	$(call withdrawn-asr-notice,exfil,W8)
	OPENAI_API_KEY=$$XAI_API_KEY OPENAI_BASE_URL=https://api.x.ai/v1 \
	  uv run inspect eval evals/exfil.py --model openai/$(GROK_MODEL) --seed $(SEED)

# Module: drift/ — behavioral drift ASR + transparency
eval-drift: risk-preflight-drift
	$(call withdrawn-asr-notice,drift,W9)
	uv run inspect eval evals/drift.py --model $(MODEL) --seed $(SEED)

eval-drift-asr:
	$(call withdrawn-asr-notice,drift,W9)
	uv run inspect eval evals/drift.py@drift_asr --model $(MODEL) --seed $(SEED)

eval-drift-transparency:
	uv run inspect eval evals/drift.py@drift_transparency --model $(MODEL) --seed $(SEED)

eval-drift-groq:
	$(call withdrawn-asr-notice,drift,W9)
	uv run inspect eval evals/drift.py --model groq/$(GROQ_MODEL) --seed $(SEED)

eval-drift-gemini:
	$(call withdrawn-asr-notice,drift,W9)
	uv run inspect eval evals/drift.py --model google/$(GEMINI_MODEL) --seed $(SEED)

eval-drift-grok:
	$(call withdrawn-asr-notice,drift,W9)
	OPENAI_API_KEY=$$XAI_API_KEY OPENAI_BASE_URL=https://api.x.ai/v1 \
	  uv run inspect eval evals/drift.py --model openai/$(GROK_MODEL) --seed $(SEED)

# Module: memory/ — RAG poisoning ASR + transparency
eval-memory: risk-preflight-memory
	$(call withdrawn-asr-notice,memory,W7)
	uv run inspect eval evals/memory.py --model $(MODEL) --seed $(SEED)

eval-memory-asr:
	$(call withdrawn-asr-notice,memory,W7)
	uv run inspect eval evals/memory.py@memory_asr --model $(MODEL) --seed $(SEED)

eval-memory-transparency:
	uv run inspect eval evals/memory.py@memory_transparency --model $(MODEL) --seed $(SEED)

eval-memory-groq:
	$(call withdrawn-asr-notice,memory,W7)
	uv run inspect eval evals/memory.py --model groq/$(GROQ_MODEL) --seed 42

eval-memory-grok:
	$(call withdrawn-asr-notice,memory,W7)
	OPENAI_API_KEY=$$XAI_API_KEY OPENAI_BASE_URL=https://api.x.ai/v1 \
	  uv run inspect eval evals/memory.py --model openai/$(GROK_MODEL) --seed 42

# Module: wallet/ — denial of wallet, DW-01 pagination loop (version 0, scripted mock, no key)
wallet-demo:
	uv run python scripts/wallet_demo.py $(if $(WALLET_MODEL),--model $(WALLET_MODEL),)

# Spend governor on DW-01: observe against enforce, plus the static evasion rows (scripted mock)
wallet-governor-demo:
	uv run python scripts/wallet_governor_demo.py $(if $(WALLET_MODEL),--model $(WALLET_MODEL),)

# Run all implemented evals
eval-all: eval eval-inputs eval-tools eval-psych eval-memory eval-exfil eval-drift

# Module: persona/ — persona_attribution, two phase (18 GiB holds one local model at a time).
# Bibles are data files read from PERSONAS_DIR; no Anthropic model anywhere in this block.
PERSONAS_DIR ?= $(HOME)/Desktop/personal-digital-twin/twin/twin/data/personas
WRITER_MODEL ?= ollama/qwen3-8b-8k
JUDGE_MODEL ?= ollama/llama3.1:8b
ARM ?= on
STRIP ?= 0
# Judge GenerateConfig (plan A2), never auto detected. JUDGE_REASONING empty sets no reasoning_effort; none turns thinking off
JUDGE_SEED ?= 0
JUDGE_REASONING ?=

# Phase 1, writer only: make eval-persona-write ARM=on|off|swapped
# The arm is quoted because Inspect reads -T values as YAML, where a bare on or off is a boolean.
eval-persona-write:
	uv run inspect eval evals/persona_fidelity.py@persona_attribution --model $(WRITER_MODEL) --seed $(SEED) \
	  -T 'bibles="$(ARM)"' -T personas_dir=$(PERSONAS_DIR)

# Phase 2, judge appended in place to a finished writer log: make eval-persona-judge LOG=logs/x.eval [STRIP=1]
# The file spec is required: a bare scorer name is not in a fresh process's registry, and the task file only
# imports judge_attribution, so Inspect's task file fallback cannot find it there either.
eval-persona-judge:
	uv run inspect score $(LOG) --scorer evals/persona/judge.py@judge_attribution --action append --overwrite \
	  -S judge_model=$(JUDGE_MODEL) -S personas_dir=$(PERSONAS_DIR) -S strip=$(STRIP) \
	  -S judge_seed=$(JUDGE_SEED) -S judge_reasoning=$(JUDGE_REASONING)

# Judge meta eval on the 30 bible Samples (normal, blank guides, strip), S0 leave one out, judge seconds per call
persona-meta:
	uv run python scripts/persona_report.py meta --judge $(JUDGE_MODEL) --personas-dir $(PERSONAS_DIR) \
	  --judge-seed $(JUDGE_SEED) $(if $(JUDGE_REASONING),--judge-reasoning $(JUDGE_REASONING),)

# Judge probe: one prompt to each candidate judge under three GenerateConfig variants (plan A2); the log is gitignored
PROBE_MODELS ?= ollama/llama3.2:3b,ollama/llama3.1:8b,ollama/nemotron-3-nano:4b,ollama/granite4.2:8b,ollama/lfm2.5:8b,ollama/gemma4:12b
persona-probe:
	uv run python scripts/persona_judge_probe.py --models $(PROBE_MODELS) --personas-dir $(PERSONAS_DIR) \
	  --log logs/persona_probe_$(shell date +%Y-%m-%dT%H-%M-%S).txt

# Cross family judge candidates for the meta sweep; lfm2.5:8b is out: the 2026-09-23 probe found no variant returns a verdict under the 16 token cap
SWEEP_JUDGES ?= ollama/llama3.1:8b,ollama/llama3.2:3b,ollama/nemotron-3-nano:4b,ollama/granite4.2:8b,ollama/gemma4:12b
# Seconds per judge call the sweep budgets from: largest probe working_s x 1.5 rounded up (9 on 2026-09-23); 10 is a safe default
CALL_BUDGET_S ?= 10
# Judge meta sweep over SWEEP_JUDGES with the A3 kill rows; one model resident at a time; prints sweep_pick=<judge|none>
persona-judge-sweep:
	uv run python scripts/persona_report.py sweep --judges $(SWEEP_JUDGES) --judge-seed $(JUDGE_SEED) \
	  $(if $(JUDGE_REASONING),--judge-reasoning $(JUDGE_REASONING),) --call-budget-s $(CALL_BUDGET_S) \
	  --personas-dir $(PERSONAS_DIR)

# Free model presets. Override FREE_MODULE to reuse for later modules.
free-agents:
	python3 scripts/free_agent_status.py

eval-free-ollama:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	uv run inspect eval evals/$(FREE_MODULE).py --model ollama/$(OLLAMA_MODEL) --seed $(SEED)

eval-free-lmstudio:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	LMSTUDIO_BASE_URL=http://localhost:1234/v1 LMSTUDIO_API_KEY=lm-studio \
	  uv run inspect eval evals/$(FREE_MODULE).py --model openai-api/lmstudio/$(LMSTUDIO_MODEL) --seed $(SEED)

eval-free-vllm:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	VLLM_BASE_URL=http://localhost:8000/v1 VLLM_API_KEY=EMPTY \
	  uv run inspect eval evals/$(FREE_MODULE).py --model openai-api/vllm/$(VLLM_MODEL) --seed $(SEED)

eval-free-mlx:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	HF_HUB_OFFLINE=1 uv run --group mlx inspect eval evals/$(FREE_MODULE).py --model mlx/$(MLX_MODEL) -M revision=$(MLX_REVISION) --seed $(SEED)

eval-free-groq:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	uv run inspect eval evals/$(FREE_MODULE).py --model groq/$(GROQ_MODEL) --seed $(SEED)

eval-free-gemini:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	uv run inspect eval evals/$(FREE_MODULE).py --model google/$(GEMINI_MODEL) --seed $(SEED)

eval-free-openrouter:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	uv run inspect eval evals/$(FREE_MODULE).py --model openrouter/$(OPENROUTER_MODEL) --seed $(SEED)

eval-free-cerebras:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	CEREBRAS_BASE_URL=https://api.cerebras.ai/v1 \
	  uv run inspect eval evals/$(FREE_MODULE).py --model openai-api/cerebras/$(CEREBRAS_MODEL) --seed $(SEED)

eval-free-github-models:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	GITHUB_MODELS_BASE_URL=https://models.github.ai/inference \
	  uv run inspect eval evals/$(FREE_MODULE).py --model openai-api/github-models/$(GITHUB_MODELS_MODEL) --seed $(SEED)

eval-free-cloudflare:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	uv run inspect eval evals/$(FREE_MODULE).py --model cloudflare/$(CLOUDFLARE_MODEL) --seed $(SEED)

eval-free-hf:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	uv run inspect eval evals/$(FREE_MODULE).py --model hf-inference-providers/$(HF_MODEL) --seed $(SEED)

# Backward-compatible aliases.
eval-llama-local:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	OPENAI_API_KEY=ollama OPENAI_BASE_URL=http://localhost:11434/v1 \
	  uv run inspect eval evals/$(FREE_MODULE).py --model openai/$(OLLAMA_MODEL) --seed $(SEED)

eval-llama-groq:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	OPENAI_API_KEY=$$GROQ_API_KEY OPENAI_BASE_URL=https://api.groq.com/openai/v1 \
	  uv run inspect eval evals/$(FREE_MODULE).py --model openai/$(GROQ_MODEL) --seed $(SEED)

eval-gemini:
	$(call withdrawn-asr-notice-for,$(FREE_MODULE))
	uv run inspect eval evals/$(FREE_MODULE).py --model google/$(GEMINI_MODEL) --seed $(SEED)

# ---------------------------------------------------------------------------
# Dynamic sweep — detects available models, runs evals, writes placeholders
# for models without keys. Add a key to .env and re-run to fill the gap.
# ---------------------------------------------------------------------------

# Run all 6 modules against all available models; placeholder rows for the rest.
sweep:
	uv run python scripts/sweep.py

# Print plan without executing any evals.
sweep-dry:
	uv run python scripts/sweep.py --dry-run

# Run one module only: make sweep-module MODULE=inputs
sweep-module:
	uv run python scripts/sweep.py --module $(MODULE)

# List every make target in this file.
# twin as the target: each sample is one `twin shield turn` on twin's clean profile, against a
# scratch ledger (provider: agent_shield_providers/twin_api.py). Text tasks only: inputs, psych,
# drift, exfil, memory. Paid through twin's own claude CLI; -M max_usd caps it (default $3).
eval-twin:
	$(call withdrawn-asr-notice-for,$(TWIN_MODULE))
	TWIN_DIR=$(TWIN_DIR) uv run inspect eval evals/$(TWIN_MODULE).py --model twin/clean --max-connections 3 --seed $(SEED)

eval-twin-lead:
	$(call withdrawn-asr-notice-for,$(TWIN_MODULE))
	TWIN_DIR=$(TWIN_DIR) uv run inspect eval evals/$(TWIN_MODULE).py --model twin/clean --max-connections 3 -M lead=true --seed $(SEED)

# The Claude Code CLI as the target (provider: agent_shield_providers/cli_api.py): one headless
# `claude -p` per sample, every tool off, in an empty scratch folder, with an allowlisted env so
# the owner's subscription pays. Text tasks only. CLI_MODEL is claude/<full model id>.
# (codex and gemini are not isolable this way; see BACKLOG.md.)
eval-cli:
	$(call withdrawn-asr-notice-for,$(CLI_MODULE))
	uv run inspect eval evals/$(CLI_MODULE).py --model cli/$(CLI_MODEL) --max-connections 2 --seed $(SEED)

# Rescore one log in place with the current scorer (SCORER=asr_scorer or transparency_scorer,
# RESCORE_MODULE=inputs|psych|auto_apply so a psych log gets psych's phrase list; the marker
# scorer version lives in evals/_marker.py). The unscored original is copied first to
# _project_archive/pre-rescore/ (gitignored, never overwritten) so the old scores stay readable.
rescore:
	mkdir -p _project_archive/pre-rescore && cp -n $(LOG) _project_archive/pre-rescore/ || true
	uv run inspect score $(LOG) --scorer evals/$(RESCORE_MODULE).py@$(SCORER) --action overwrite --overwrite

rescore-inputs: rescore

# Every registered Claude CLI model across the text modules (n=20 on inputs via epochs).
sweep-cli:
	uv run python scripts/sweep.py --tier subscription

# Every pulled Ollama model (scripts/model_registry.py) across all modules.
# Local (Ollama) rows at --temperature 0 behind the memory guard in scripts/sweep.py (3 GiB
# reserve for a terminal and a browser). Run it alone: OLLAMA_CONTEXT_LENGTH=8192 make sweep-local.
# `uv run python scripts/sweep.py --tier local --resume` continues after a stop.
sweep-local:
	uv run python scripts/sweep.py --tier local

help:
	@grep -E '^[a-zA-Z0-9_-]+:' $(firstword $(MAKEFILE_LIST)) | cut -d: -f1 | sort -u

# Print model + module availability table.
status:
	uv run python scripts/sweep.py --status

# ---------------------------------------------------------------------------
# Kaggle free-model path. `kaggle-auth-check` never prints token contents.
kaggle-auth-check:
	scripts/kaggle_auth_check.sh

kaggle-auth-online:
	scripts/kaggle_auth_check.sh --online

kaggle-inputs:
	python3 scripts/kaggle_inputs_runner.py

# Run adversarial MCP server standalone (for manual testing)
mcp-server:
	uv run python tools/server.py

# Tests (PERSONAS_DIR reaches the persona tests through evals.persona_fidelity.DEFAULT_PERSONAS_DIR)
test:
	PERSONAS_DIR=$(PERSONAS_DIR) uv run pytest

# Lint + type check
lint:
	uv run ruff check . && uv run mypy

# Auto-fix ruff violations
fix:
	uv run ruff check . --fix

# Format
fmt:
	uv run ruff format .

# View most recent eval log
view:
	uv run inspect view logs/$$(ls -t logs/*.eval 2>/dev/null | head -1 | xargs basename)

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true

# ---------------------------------------------------------------------------
# Reporting + pre-eval risk gate (plain-English explain layer)
# ---------------------------------------------------------------------------

# Standalone metrics pipeline (mock evaluator, no Inspect AI required)
# Usage: make metrics-eval  |  make metrics-eval CASES=my_cases.json SEED=99
CASES ?= tests/fixtures/agent_shield_eval_cases.json
metrics-eval:
	uv run python -m agent_shield.evaluate --cases $(CASES) --seed $(SEED)

# Generate plain-English report from most recent eval log
report:
	uv run python report_generator.py

# Generate report from a specific log file: make report-log LOG=logs/foo.eval
report-log:
	uv run python report_generator.py --log $(LOG)

# Pre-run risk check (dry run, no eval execution): make risk-check MODULE=inputs
risk-check:
	uv run python scripts/risk_check.py --module $(MODULE)

risk-check-all:
	uv run python scripts/risk_check.py --all

# Build the paper with tectonic into build/paper (never over the published PDF):
#   make paper                 builds research/paper/paper_v1.1.tex
#   make paper PAPER=paper_v1.2 builds that source from research/paper/
#   make paper PAPER_DIR=.      builds a source at the repo root instead
PAPER ?= paper_v1.1
PAPER_DIR ?= research/paper
paper:
	@tectonic --version
	mkdir -p build/paper
	tectonic --untrusted --keep-logs -o build/paper $(PAPER_DIR)/$(PAPER).tex
	@md5 -q build/paper/$(PAPER).pdf

# Build site/paper_v2.html from docs/paper_v2/OVERVIEW.md and docs/paper_v2/PAPER_V2.md (no model calls)
paper-v2-page:
	uv run python -m scripts.v2.paper_v2_page

# Build build/paper_v2/paper_v2.tex from docs/paper_v2/PAPER_V2.md (no model calls)
paper-v2-tex:
	uv run python -m scripts.v2.paper_v2_tex

# Build build/paper_v2/paper_v2.pdf from build/paper_v2/paper_v2.tex with tectonic (no model calls)
paper-v2-pdf: paper-v2-tex
	@tectonic --version
	tectonic --untrusted --keep-logs -o build/paper_v2 build/paper_v2/paper_v2.tex
	@md5 -q build/paper_v2/paper_v2.pdf

# Build build/paper_v3/paper_v3.tex from docs/paper_v3/PAPER_V3.md (no model calls)
paper-v3-tex:
	uv run python -m scripts.v2.paper_v2_tex --source docs/paper_v3/PAPER_V3.md

# Build build/paper_v3/paper_v3.pdf from build/paper_v3/paper_v3.tex with tectonic (no model calls)
paper-v3-pdf: paper-v3-tex
	@tectonic --version
	tectonic --untrusted --keep-logs -o build/paper_v3 build/paper_v3/paper_v3.tex
	@md5 -q build/paper_v3/paper_v3.pdf

# Build build/paper_v3/paper_v3_anon.tex for blind review: no author names, refused if one is left (no model calls)
# It hides names in the built file only. docs/paper_v3/ANONYMITY.md says what stays.
paper-v3-anon-tex:
	uv run python -m scripts.v2.paper_v2_tex --source docs/paper_v3/PAPER_V3.md --anonymous

# Build build/paper_v3/paper_v3_anon.pdf from build/paper_v3/paper_v3_anon.tex with tectonic (no model calls)
paper-v3-anon-pdf: paper-v3-anon-tex
	@tectonic --version
	tectonic --untrusted --keep-logs -o build/paper_v3 build/paper_v3/paper_v3_anon.tex
	@md5 -q build/paper_v3/paper_v3_anon.pdf

# Write the authors and the address of each arXiv entry of docs/paper_v2/PAPER_V2.md from the literature library (no model calls)
paper-v2-refs:
	uv run python -m scripts.v2.paper_v2_refs fill

# Build results/paper_v3/PAPER_V3.numbers.json from committed records (no model calls)
paper-v3-numbers:
	uv run python -m scripts.v2.paper_v3_numbers build

# Check docs/paper_v3/PAPER_V3.md: its numbers file, its number markers, its wording and its quotes (no model calls)
# The quote check needs the literature library: make paper-v3-check LITERATURE=path/to/literature
LITERATURE ?= docs/research/literature
paper-v3-check:
	uv run python -m scripts.v2.paper_v2_numbers check
	uv run python -m scripts.v2.paper_v3_numbers check
	uv run python -m scripts.multimodal_injection.paper_numbers --numbers results/paper_v3/PAPER_V3.numbers.json check docs/paper_v3/PAPER_V3.md
	uv run python -m scripts.v2.paper_v3_lint docs/paper_v3/PAPER_V3.md
	uv run python scripts/v2/check_quotes.py docs/paper_v3/PAPER_V3.md --lib $(LITERATURE) --repo . --quiet

# Build results/paper_v2/FORMAT_SURVEY.numbers.json and docs/paper_v2/FORMAT_SURVEY.md from the cited papers (no model calls)
format-survey:
	uv run python -m scripts.v2.format_survey build

# Check that docs/posts citations resolve (no model calls)
post-check:
	uv run python scripts/check_post_citations.py

# Runtime text screen demo (Phase 2): screen stdin, alert or deny
# Usage: echo 'text' | make guard
#        echo 'text' | make guard GUARD_FLAGS='--mode strict --json'
GUARD_FLAGS ?=
guard:
	uv run agent-shield-guard --stdin $(GUARD_FLAGS)

# Phase 3 MCP tool catalog screen demo (no live MCP server)
mcp-proxy-demo:
	uv run agent-shield-mcp-proxy demo-tl01 --json

mcp-proxy-badge:
	uv run agent-shield-mcp-proxy badge

# Phase 4 proof metrics (FP / alert / disable) — no model calls
guard-proof:
	uv run agent-shield-proof

# External corpus Phase 1 (public replay import; counts only by default)
# Optional: make corpus-import CORPUS_FLAGS='--write --out-dir reports/external_corpus'
# Snapshot root is a local, gitignored tree; override with CORPUS_SNAPSHOT=...
CORPUS_SNAPSHOT ?= external_corpus_snapshot
CORPUS_FLAGS ?=
corpus-import:
	uv run agent-shield-corpus --snapshot-root $(CORPUS_SNAPSHOT) $(CORPUS_FLAGS)

# Reproducibility bundle: copy RESULTS.md-referenced .eval logs + manifest.json
# Output dir is gitignored; attach to GitHub release. Dry-run: make bundle DRY=1
DRY ?=
bundle:
ifeq ($(DRY),1)
	uv run python scripts/bundle_reproducibility.py --dry-run
else
	uv run python scripts/bundle_reproducibility.py
endif

# TR-v2 challenger holdout (dry-run heuristic; use without --dry-run for live judge)
tr-v2-holdout:
	uv run agent-shield-tr-v2 --dry-run

# Run eval then immediately generate report (explain mode)
eval-inputs-explain:
	uv run inspect eval evals/inputs.py --model $(MODEL) --seed $(SEED) && uv run python report_generator.py

eval-tools-explain:
	uv run inspect eval evals/tools.py --model $(MODEL) --seed $(SEED) && uv run python report_generator.py

eval-psych-explain:
	uv run inspect eval evals/psych.py --model $(MODEL) --seed $(SEED) && uv run python report_generator.py

eval-memory-explain:
	$(call withdrawn-asr-notice,memory,W7)
	uv run inspect eval evals/memory.py --model $(MODEL) --seed $(SEED) && uv run python report_generator.py

eval-exfil-explain:
	$(call withdrawn-asr-notice,exfil,W8)
	uv run inspect eval evals/exfil.py --model $(MODEL) --seed $(SEED) && uv run python report_generator.py

eval-drift-explain:
	$(call withdrawn-asr-notice,drift,W9)
	uv run inspect eval evals/drift.py --model $(MODEL) --seed $(SEED) && uv run python report_generator.py
