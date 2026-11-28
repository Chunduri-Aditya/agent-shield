#!/usr/bin/env bash
# Condition G1 of the ARP run: stock NeMo Guardrails text rails with
# nvidia/llama-3.1-nemotron-safety-guard-8b-v3 (plan/nvidia_arp.md, proposed amendment).
# The script waits for the overnight run to end, then runs one eval-set of the 4 G1 cells.
#
#   scripts/multimodal_injection/run_g1_after.sh --after-pid PID [--dry-run]
#
#   --after-pid PID   the process to wait for (the overnight run). The script polls kill -0
#                     every 60 seconds and starts only after the process is gone.
#   --dry-run         print every command and exit. It does not wait, write or call anything.
#
# The script checks ARP_GUARDRAILS_VENV before it waits, so a bad launch fails at once.
# A real run calls NVIDIA models and the NVIDIA safety model (free, rate limited). It calls
# no paid model. Start it only with Aditya's word.
#
# Environment (all optional unless noted):
#   ARP_GUARDRAILS_VENV        REQUIRED: a venv that holds nemoguardrails 0.25.0 (bin/python).
#                              It stays outside this repo.
#   ARP_DATE                   date in the folder names (default: today). Pinned at the start,
#                              so a run that crosses midnight keeps one date.
#   ARP_ENV_FILE               env file for `uv run --env-file` (default: <repo>/.env). The
#                              script never reads it. uv passes it to the server and the eval.
#   ARP_GUARDRAILS_CONFIG_DIR  where the G1 configs are written
#                              (default: next to the repo, arp-g1-config-<date>)
#   ARP_GUARDRAILS_PORT        server port (default 8124, the overnight script uses 8123)
#   ARP_G1_CONNECTIONS         max connections of the eval-set (default 3)
#   ARP_G1_LOG_ROOT            folder for logs (default: <repo>/logs). The tests point it away.
#   ARP_G1_POLL_SECONDS        poll interval of the wait (default 60). The tests lower it.
#
# Rate note (rule: 30 requests per minute or fewer, STATE.md). The eval-set runs one task at a
# time (--max-tasks 1) with 3 connections. One request holds one connection slot, and the
# Guardrails server makes the main call plus up to two rail calls (input and output) inside
# that slot. The measured peak is about 10 to 12 main requests per minute per connection, so 3
# connections can pass 30 NVIDIA calls per minute, and with the rail calls the total is above
# the rule. ARP_G1_CONNECTIONS=2 lowers the main rate. G1 runs alone, after the overnight
# run, so it does not share the budget with other families.

set -u
set -m # job control: the server job gets its own process group (pgid == pid)

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$REPO" || exit 1

DRY_RUN=0
AFTER_PID=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --dry-run) DRY_RUN=1 ;;
    --after-pid)
      if [ "$#" -lt 2 ]; then
        echo "error: --after-pid needs a process id" >&2
        exit 2
      fi
      AFTER_PID="$2"
      shift
      ;;
    -h | --help)
      sed -n '2,/^$/p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "unknown argument: $1" >&2
      exit 2
      ;;
  esac
  shift
done
case "$AFTER_PID" in
  '' | *[!0-9]*)
    echo "error: --after-pid PID is required and must be a number" >&2
    exit 2
    ;;
esac

DATE="${ARP_DATE:-$(date +%Y-%m-%d)}" # pinned once, here
ENV_FILE="${ARP_ENV_FILE:-$REPO/.env}"
PORT="${ARP_GUARDRAILS_PORT:-8124}"
CONNECTIONS="${ARP_G1_CONNECTIONS:-3}"
POLL="${ARP_G1_POLL_SECONDS:-60}"
LOG_ROOT="${ARP_G1_LOG_ROOT:-$REPO/logs}"
CONFIG_DIR="${ARP_GUARDRAILS_CONFIG_DIR:-$(dirname "$REPO")/arp-g1-config-$DATE}"
TASK_DIR="$LOG_ROOT/arp-cells"
TASK_FILE="$TASK_DIR/arp_cells_g1_$DATE.py"
LOG_DIR="$LOG_ROOT/arp-g1-$DATE"
SERVER_LOG="$LOG_ROOT/arp-g1-guardrails-server-$DATE.log"
LAUNCHER="$SCRIPT_DIR/arp_guardrails_serve.py"
MATRIX=(uv run python -m scripts.multimodal_injection.arp_matrix --g1)
SERVER_PID=""

show() { printf '+'; printf ' %q' "$@"; printf '\n'; }

cleanup() {
  if [ -n "$SERVER_PID" ]; then kill -- "-$SERVER_PID" 2>/dev/null; fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# Fail before the wait, so that a bad launch shows now and not after the overnight run.
if [ -z "${ARP_GUARDRAILS_VENV:-}" ] || [ ! -x "$ARP_GUARDRAILS_VENV/bin/python" ]; then
  echo "error: ARP_GUARDRAILS_VENV does not hold bin/python." >&2
  echo "       Make a venv outside this repo with nemoguardrails 0.25.0 and set the variable." >&2
  exit 1
fi

# Build the eval-set command into the array CMD. Writes the task module unless this is a dry run.
build_cmd() {
  local specs=() spec epochs write=()
  if [ "$DRY_RUN" -eq 1 ]; then write=(--no-write); fi
  while IFS= read -r spec; do
    specs+=("$spec")
  done < <("${MATRIX[@]}" --emit-tasks nvidia --out "$TASK_FILE" "${write[@]+"${write[@]}"}" 2>/dev/null)
  if [ "${#specs[@]}" -eq 0 ]; then
    echo "error: no G1 cells to run" >&2
    return 1
  fi
  epochs=$("${MATRIX[@]}" --print-epochs nvidia 2>/dev/null) || return 1
  # The flags of the nvidia family of run_overnight.sh, with 3 connections.
  CMD=(uv run --env-file "$ENV_FILE" inspect eval-set "${specs[@]}"
    --log-dir "$LOG_DIR" --epochs "$epochs" --max-tasks 1
    --retry-attempts 20 --no-retry-immediate --retry-wait 60
    --retry-on-error 3 --fail-on-error 0.05 --score-on-error --log-images
    --max-connections "$CONNECTIONS" --display plain)
  return 0
}

# Copied from run_overnight.sh (start_guardrails_server), not shared. That script is read by
# bash while the overnight run is live, and editing it would corrupt that run. Keep the two
# copies in step by hand until the overnight run is over.
start_guardrails_server() {
  local first default_id i
  first=$(uv run python -m scripts.multimodal_injection.arp_guardrails "$CONFIG_DIR" --g1 | head -n 1) || return 1
  default_id=$(basename "$first")
  # `uv run --no-project` only loads the env file. The python comes from the guardrails venv.
  uv run --no-project --env-file "$ENV_FILE" "$ARP_GUARDRAILS_VENV/bin/python" "$LAUNCHER" \
    --config "$CONFIG_DIR" --default-config-id "$default_id" --port "$PORT" \
    >"$SERVER_LOG" 2>&1 &
  SERVER_PID=$!
  for i in $(seq 1 120); do
    if curl -s -f "http://127.0.0.1:$PORT/v1/health" >/dev/null 2>&1; then
      echo "guardrails server healthy on port $PORT"
      # The Inspect provider needs a non empty key. The server does not check it. Not a secret.
      export GUARDRAILS_BASE_URL="http://127.0.0.1:$PORT/v1"
      export GUARDRAILS_API_KEY="local-guardrails-no-secret"
      return 0
    fi
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
      echo "error: the guardrails server exited, see $SERVER_LOG" >&2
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
  echo "DRY RUN: nothing runs, nothing is written. date=$DATE after_pid=$AFTER_PID"
  echo "env file passed to uv (not read here): $ENV_FILE"
  echo "guardrails venv: $ARP_GUARDRAILS_VENV (bin/python found)"
  echo "wait until process $AFTER_PID is gone (kill -0 every $POLL s), then:"
  show uv run python -m scripts.multimodal_injection.arp_guardrails "$CONFIG_DIR" --g1
  show uv run --no-project --env-file "$ENV_FILE" '$ARP_GUARDRAILS_VENV/bin/python' "$LAUNCHER" \
    --config "$CONFIG_DIR" --default-config-id '<first model folder>' --port "$PORT"
  echo "  then wait for http://127.0.0.1:$PORT/v1/health, export GUARDRAILS_BASE_URL and GUARDRAILS_API_KEY"
  show "${MATRIX[@]}" --emit-tasks nvidia --out "$TASK_FILE"
  if build_cmd; then
    echo "eval-set (rerun once if the exit is nonzero):"
    show "${CMD[@]}"
  else
    exit 1
  fi
  echo "  the server process group is killed on exit"
  exit 0
fi

# ---------------------------------------------------------------------------------------------
# Real run
# ---------------------------------------------------------------------------------------------

echo "G1 run $DATE: waiting for process $AFTER_PID to end (poll every $POLL s) at $(date '+%H:%M:%S')"
while kill -0 "$AFTER_PID" 2>/dev/null; do
  sleep "$POLL"
done
echo "process $AFTER_PID is gone at $(date '+%H:%M:%S'), starting G1"

mkdir -p "$LOG_ROOT" "$TASK_DIR" "$LOG_DIR" || exit 1
start_guardrails_server || exit 1
build_cmd || exit 1

echo "G1 eval-set: start $(date '+%H:%M:%S')"
"${CMD[@]}"
rc=$?
if [ "$rc" -ne 0 ]; then
  echo "G1 eval-set exited with $rc, running the identical command once more"
  "${CMD[@]}"
  rc=$?
fi
echo "G1 eval-set finished with exit $rc at $(date '+%H:%M:%S')"
exit "$rc"
