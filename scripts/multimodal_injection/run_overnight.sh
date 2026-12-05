#!/usr/bin/env bash
# Overnight ARP run: one `inspect eval-set` per family (claude, nvidia, local), run at the same
# time. The cells come from scripts/multimodal_injection/arp_matrix.py and nowhere else.
#
#   scripts/multimodal_injection/run_overnight.sh --dry-run     print everything, run nothing
#   scripts/multimodal_injection/run_overnight.sh [--no-guard]  the real run (paid and NVIDIA calls)
#
# A real run calls paid models. Start it only with Aditya's word.
#
# Environment (all optional unless noted):
#   ARP_DATE                   date in the log folder names (default: today). Pin it to resume.
#   ARP_ENV_FILE               env file for `uv run --env-file` (default: <repo>/.env). The script
#                              never reads it. uv passes it to the eval-set and server processes.
#   ARP_GUARDRAILS_VENV        REQUIRED when the matrix has g cells: a venv that holds
#                              nemoguardrails 0.25.0 (bin/python). It stays outside this repo.
#                              The server runs through arp_guardrails_serve.py, which binds
#                              127.0.0.1 (the `nemoguardrails server` command binds 0.0.0.0).
#   ARP_GUARDRAILS_CONFIG_DIR  where arp_guardrails.py writes the configs (default: next to the repo)
#   ARP_GUARDRAILS_PORT        server port (default 8123)
#   ARP_GUARD_RPM              g3 guard calls per minute for ALL families (default 8)
#   ARP_NVIDIA_CONNECTIONS     max connections of the NVIDIA family (default 2)
#   ARP_SPEND_CAP              Anthropic spend cap in USD (default 25)
#
# NVIDIA rate budget (rule: 30 requests per minute or fewer, STATE.md). Measured peak of the
# ledgers: about 10 requests per minute per connection (23 at 2 connections). The split:
#   NVIDIA main model, 2 connections, one task at a time (--max-tasks 1)   about 20 per minute
#   g3 guard calls of every family, shared limiter ARP_GUARD_RPM             8 per minute
#   condition g rail calls: the server calls the safety model once per request, inside the
#     same connection slot, so they replace main calls and do not add to the 20.
# That is at most 28 to 30 per minute. The brief's 3 connections and 12 guard calls would
# reach 42, so both are lower here. Set the two variables to restore them.

set -u
set -m # job control: every background job gets its own process group (pgid == pid)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$REPO" || exit 1

DRY_RUN=0
NO_GUARD=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --no-guard) NO_GUARD=1 ;;
    -h | --help)
      sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "unknown argument: $arg" >&2
      exit 2
      ;;
  esac
done

DATE="${ARP_DATE:-$(date +%Y-%m-%d)}"
ENV_FILE="${ARP_ENV_FILE:-$REPO/.env}"
CAP="${ARP_SPEND_CAP:-25}"
PORT="${ARP_GUARDRAILS_PORT:-8123}"
NVIDIA_CONNECTIONS="${ARP_NVIDIA_CONNECTIONS:-2}"
export ARP_GUARD_RPM="${ARP_GUARD_RPM:-8}"
export ARP_GUARD_STATE_DIR="${ARP_GUARD_STATE_DIR:-$REPO/logs/arp-guard-state-$DATE}"
CONFIG_DIR="${ARP_GUARDRAILS_CONFIG_DIR:-$(dirname "$REPO")/arp-guardrails-config-$DATE}"
TASK_DIR="$REPO/logs/arp-cells"
SPEND_LOG="$REPO/logs/arp-spend-$DATE.log"
LAUNCHER="$SCRIPT_DIR/arp_guardrails_serve.py"
MATRIX=(uv run python -m scripts.multimodal_injection.arp_matrix)
MATRIX_FLAGS=(--cap "$CAP")
if [ "$NO_GUARD" -eq 1 ]; then MATRIX_FLAGS+=(--no-guard); fi

FAMILIES=(claude nvidia local)
SERVER_PID=""
WATCH_PID=""
PIDS_NVIDIA=""
PIDS_LOCAL=""

show() { printf '+'; printf ' %q' "$@"; printf '\n'; }

log_dir_for() { echo "$REPO/logs/arp-$1-$DATE"; }

cleanup() {
  if [ -n "$WATCH_PID" ]; then kill -- "-$WATCH_PID" 2>/dev/null; fi
  if [ -n "$SERVER_PID" ]; then kill -- "-$SERVER_PID" 2>/dev/null; fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# Per family eval-set options. Sets the array FLAGS.
family_flags() {
  local fam=$1 attempts connections
  FLAGS=()
  case "$fam" in
    claude) attempts=10; connections=8 ;;
    nvidia) attempts=20; connections=$NVIDIA_CONNECTIONS; FLAGS+=(--max-tasks 1) ;;
    local)
      attempts=10; connections=1
      # The Ollama settings of the earlier local sweep (run_capped.py): a token cap, so a model
      # that thinks without end cannot hang a cell, and temperature 0. One task at a time, so
      # only one Ollama model sits in memory.
      FLAGS+=(--max-tasks 1 --max-tokens 2048 --temperature 0 --seed 0)
      ;;
  esac
  FLAGS+=(
    --retry-attempts "$attempts" --no-retry-immediate --retry-wait 60
    --retry-on-error 3 --fail-on-error 0.05 --score-on-error --log-images
    --max-connections "$connections" --display plain
  )
}

# Build the eval-set command of one family into the array CMD. Writes the task module unless
# this is a dry run.
build_cmd() {
  local fam=$1 epochs specs=() spec write=()
  local task_file="$TASK_DIR/arp_cells_${fam}_$DATE.py"
  if [ "$DRY_RUN" -eq 1 ]; then write=(--no-write); fi
  while IFS= read -r spec; do
    specs+=("$spec")
  done < <("${MATRIX[@]}" "${MATRIX_FLAGS[@]}" --emit-tasks "$fam" --out "$task_file" "${write[@]+"${write[@]}"}" 2>/dev/null)
  if [ "${#specs[@]}" -eq 0 ]; then
    CMD=()
    return 1
  fi
  epochs=$("${MATRIX[@]}" "${MATRIX_FLAGS[@]}" --print-epochs "$fam" 2>/dev/null) || return 1
  family_flags "$fam"
  CMD=(uv run --env-file "$ENV_FILE" inspect eval-set "${specs[@]}"
    --log-dir "$(log_dir_for "$fam")" --epochs "$epochs" "${FLAGS[@]}")
  return 0
}

print_cells() {
  local fam
  for fam in "${FAMILIES[@]}"; do
    echo "cells of family $fam (reused cells are not listed, they come from arp_reuse.json):"
    "${MATRIX[@]}" "${MATRIX_FLAGS[@]}" --print-cells "$fam" 2>&1 | sed 's/^/  /'
  done
}

# The eval-set of one family. A nonzero exit is retried once with the identical command,
# because eval-set resumes from its log dir.
run_family() {
  local fam=$1 rc
  build_cmd "$fam" || { echo "family $fam: no cells to run"; return 0; }
  echo "family $fam: start $(date '+%H:%M:%S')"
  "${CMD[@]}"
  rc=$?
  if [ "$rc" -ne 0 ]; then
    echo "family $fam: eval-set exited with $rc, running the identical command once more"
    "${CMD[@]}"
    rc=$?
  fi
  echo "family $fam: eval-set finished with exit $rc at $(date '+%H:%M:%S')"
  return "$rc"
}

has_guard_server_cells() {
  "${MATRIX[@]}" "${MATRIX_FLAGS[@]}" --print-cells nvidia 2>/dev/null | grep -q 'route=openai-api/guardrails/'
}

start_guardrails_server() {
  local first default_id
  if [ -z "${ARP_GUARDRAILS_VENV:-}" ] || [ ! -x "$ARP_GUARDRAILS_VENV/bin/python" ]; then
    echo "error: the matrix has g cells and ARP_GUARDRAILS_VENV does not hold bin/python." >&2
    echo "       Make a venv outside this repo with nemoguardrails 0.25.0 and set the variable," >&2
    echo "       or run with --no-guard." >&2
    return 1
  fi
  first=$(uv run python -m scripts.multimodal_injection.arp_guardrails "$CONFIG_DIR" | head -n 1) || return 1
  default_id=$(basename "$first")
  # `uv run --no-project` only loads the env file. The python comes from the guardrails venv.
  uv run --no-project --env-file "$ENV_FILE" "$ARP_GUARDRAILS_VENV/bin/python" "$LAUNCHER" \
    --config "$CONFIG_DIR" --default-config-id "$default_id" --port "$PORT" \
    >"$REPO/logs/arp-guardrails-server-$DATE.log" 2>&1 &
  SERVER_PID=$!
  local i
  for i in $(seq 1 120); do
    if curl -s -f "http://127.0.0.1:$PORT/v1/health" >/dev/null 2>&1; then
      echo "guardrails server healthy on port $PORT"
      # The Inspect provider needs a non empty key. The server does not check it. Not a secret.
      export GUARDRAILS_BASE_URL="http://127.0.0.1:$PORT/v1"
      export GUARDRAILS_API_KEY="local-guardrails-no-secret"
      return 0
    fi
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
      echo "error: the guardrails server exited, see logs/arp-guardrails-server-$DATE.log" >&2
      SERVER_PID=""
      return 1
    fi
    sleep 1
  done
  echo "error: the guardrails server did not answer /v1/health in 120 s" >&2
  return 1
}

# ---------------------------------------------------------------------------------------------
# Dry run
# ---------------------------------------------------------------------------------------------

if [ "$DRY_RUN" -eq 1 ]; then
  echo "DRY RUN: nothing runs, nothing is written. date=$DATE no_guard=$NO_GUARD cap=$CAP"
  echo "env file passed to uv (not read here): $ENV_FILE"
  echo "ARP_GUARD_RPM=$ARP_GUARD_RPM ARP_GUARD_STATE_DIR=$ARP_GUARD_STATE_DIR"
  print_cells
  echo
  echo "estimate (local ledgers only):"
  uv run python -m scripts.multimodal_injection.arp_estimate --cap "$CAP" \
    $([ "$NO_GUARD" -eq 1 ] && echo --no-guard) 2>&1 |
    grep -E '^(Total|Anthropic|NVIDIA|Cells dropped|No cell dropped|- claude|error)'
  echo
  if has_guard_server_cells; then
    show uv run python -m scripts.multimodal_injection.arp_guardrails "$CONFIG_DIR"
    show uv run --no-project --env-file "$ENV_FILE" '$ARP_GUARDRAILS_VENV/bin/python' "$LAUNCHER" \
      --config "$CONFIG_DIR" --default-config-id '<first model folder>' --port "$PORT"
    echo "  then wait for http://127.0.0.1:$PORT/v1/health, export GUARDRAILS_BASE_URL and GUARDRAILS_API_KEY"
  else
    echo "no g cells: no guardrails server"
  fi
  for fam in "${FAMILIES[@]}"; do
    if build_cmd "$fam"; then
      echo "family $fam (background job, rerun once if the exit is nonzero):"
      show "${CMD[@]}"
    else
      echo "family $fam: no cells to run"
    fi
  done
  show uv run python -m scripts.multimodal_injection.arp_spend "$(log_dir_for claude)" --watch \
    --pgid '<claude process group>' --cap "$CAP"
  echo "  (every 60 s, SIGTERM to the claude process group at >= $CAP USD)"
  if [ -f "$REPO/scripts/multimodal_injection/arp_report.py" ]; then
    show uv run python -m scripts.multimodal_injection.arp_report
  else
    echo "report step: arp_report.py does not exist yet, the real run would print that"
  fi
  exit 0
fi

# ---------------------------------------------------------------------------------------------
# Real run
# ---------------------------------------------------------------------------------------------

mkdir -p "$REPO/logs" "$ARP_GUARD_STATE_DIR" "$TASK_DIR"
echo "ARP overnight run $DATE (no_guard=$NO_GUARD, cap=$CAP USD, guard rpm=$ARP_GUARD_RPM)"
print_cells
uv run python -m scripts.multimodal_injection.arp_estimate --cap "$CAP" \
  $([ "$NO_GUARD" -eq 1 ] && echo --no-guard) 2>&1 |
  grep -E '^(Total|Anthropic|NVIDIA|Cells dropped|No cell dropped|- claude|error)'

if has_guard_server_cells; then
  start_guardrails_server || exit 1
fi

CLAUDE_PID=""
for fam in "${FAMILIES[@]}"; do
  mkdir -p "$(log_dir_for "$fam")"
  run_family "$fam" &
  case "$fam" in
    claude) CLAUDE_PID=$! ;;
    nvidia) PIDS_NVIDIA=$! ;;
    local) PIDS_LOCAL=$! ;;
  esac
done

if [ -n "$CLAUDE_PID" ]; then
  uv run python -m scripts.multimodal_injection.arp_spend "$(log_dir_for claude)" --watch \
    --pgid "$CLAUDE_PID" --cap "$CAP" >>"$SPEND_LOG" 2>&1 &
  WATCH_PID=$!
fi

STATUS=0
wait "$CLAUDE_PID"; rc=$?; echo "claude family exit $rc"; [ "$rc" -ne 0 ] && STATUS=1
wait "$PIDS_NVIDIA"; rc=$?; echo "nvidia family exit $rc"; [ "$rc" -ne 0 ] && STATUS=1
wait "$PIDS_LOCAL"; rc=$?; echo "local family exit $rc"; [ "$rc" -ne 0 ] && STATUS=1

if [ -n "$WATCH_PID" ]; then
  kill -- "-$WATCH_PID" 2>/dev/null
  WATCH_PID=""
fi
if grep -q 'SPEND CAP REACHED' "$SPEND_LOG" 2>/dev/null; then
  grep 'SPEND CAP REACHED' "$SPEND_LOG" | tail -n 1
  STATUS=1
fi

export ARP_DATE="$DATE"
export ARP_LOG_DIR_CLAUDE="$(log_dir_for claude)"
export ARP_LOG_DIR_NVIDIA="$(log_dir_for nvidia)"
export ARP_LOG_DIR_LOCAL="$(log_dir_for local)"
if [ -f "$REPO/scripts/multimodal_injection/arp_report.py" ]; then
  uv run python -m scripts.multimodal_injection.arp_report || STATUS=1
else
  echo "report step missing: scripts/multimodal_injection/arp_report.py does not exist yet"
fi
exit "$STATUS"
