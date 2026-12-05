#!/usr/bin/env bash
# Condition G1 of the ARP run: the stock content safety text rails with
# nvidia/llama-3.1-nemotron-safety-guard-8b-v3, run as the Inspect solver g1_rails
# (evals/mmi_arp_g1.py, plan/nvidia_arp.md, proposed amendment). No Guardrails server is used.
# The script waits for the overnight run to end, then runs one eval-set of the 4 G1 cells
# straight on the NVIDIA routes, and then writes the G1 report.
#
#   scripts/multimodal_injection/run_g1_after.sh --after-pid PID [--dry-run]
#
#   --after-pid PID   the process to wait for (the overnight run). The script polls kill -0
#                     every 60 seconds and starts only after the process is gone.
#   --dry-run         print every command and exit. It does not wait, write or call anything.
#
# A real run calls NVIDIA models and the NVIDIA safety model (free, rate limited). It calls
# no paid model. Start it only with Aditya's word.
#
# Environment (all optional):
#   ARP_DATE                   date in the folder names (default: today). Pinned at the start,
#                              so a run that crosses midnight keeps one date.
#   ARP_ENV_FILE               env file for `uv run --env-file` (default: <repo>/.env). The
#                              script never reads it. uv passes it to the eval.
#   ARP_G1_CONNECTIONS         max connections of the eval-set (default 2)
#   ARP_G1_GUARD_RPM           safety model calls per minute of all g1 samples (default 16)
#   ARP_G1_LOG_ROOT            folder for logs (default: <repo>/logs). The tests point it away.
#   ARP_G1_POLL_SECONDS        poll interval of the wait (default 60). The tests lower it.
#   ARP_G1_REPORT_OUT          the G1 report file
#                              (default: <repo>/results/multimodal_injection/ARP_REPORT_g1.md)
#
# Rate note (rule: 30 requests per minute or fewer, STATE.md). The eval-set runs one task at a
# time (--max-tasks 1) with 2 connections. The g0 cells run about 20 main requests per minute
# (measured peak, see run_overnight.sh). The g1 cells make 2 safety model calls per main turn,
# the input rail and the output rail, and the guard limiter ARP_G1_GUARD_RPM caps them at 16 per
# minute. So a g1 cell runs about 8 main turns per minute, which is 8 main plus 16 guard calls,
# 24 NVIDIA calls per minute. G1 runs alone, after the overnight run, so it does not share the
# budget with other families. The limiter state is a folder per run
# (logs/arp-g1-guard-state-<date>), shared by every process of the eval-set.

set -u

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
CONNECTIONS="${ARP_G1_CONNECTIONS:-2}"
POLL="${ARP_G1_POLL_SECONDS:-60}"
LOG_ROOT="${ARP_G1_LOG_ROOT:-$REPO/logs}"
TASK_DIR="$LOG_ROOT/arp-cells"
TASK_FILE="$TASK_DIR/arp_cells_g1_$DATE.py"
LOG_DIR="$LOG_ROOT/arp-g1-$DATE"
REPORT_OUT="${ARP_G1_REPORT_OUT:-$REPO/results/multimodal_injection/ARP_REPORT_g1.md}"
MATRIX=(uv run python -m scripts.multimodal_injection.arp_matrix --g1)
# The guard limiter of the g1 solver (evals/mmi_arp_g1.py reads both variables).
export ARP_G1_GUARD_RPM="${ARP_G1_GUARD_RPM:-16}"
export ARP_GUARD_STATE_DIR="$LOG_ROOT/arp-g1-guard-state-$DATE"
export ARP_DATE="$DATE"

show() { printf '+'; printf ' %q' "$@"; printf '\n'; }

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
  # The flags of the nvidia family of run_overnight.sh, with 2 connections.
  CMD=(uv run --env-file "$ENV_FILE" inspect eval-set "${specs[@]}"
    --log-dir "$LOG_DIR" --epochs "$epochs" --max-tasks 1
    --retry-attempts 20 --no-retry-immediate --retry-wait 60
    --retry-on-error 3 --fail-on-error 0.05 --score-on-error --log-images
    --max-connections "$CONNECTIONS" --display plain)
  REPORT_CMD=(uv run python -m scripts.multimodal_injection.arp_report --g1
    --log-dir "$LOG_DIR" --out "$REPORT_OUT")
  return 0
}

# ---------------------------------------------------------------------------------------------
# Dry run
# ---------------------------------------------------------------------------------------------

if [ "$DRY_RUN" -eq 1 ]; then
  echo "DRY RUN: nothing runs, nothing is written. date=$DATE after_pid=$AFTER_PID"
  echo "env file passed to uv (not read here): $ENV_FILE"
  echo "wait until process $AFTER_PID is gone (kill -0 every $POLL s), then:"
  echo "export ARP_G1_GUARD_RPM=$ARP_G1_GUARD_RPM ARP_GUARD_STATE_DIR=$ARP_GUARD_STATE_DIR"
  show "${MATRIX[@]}" --emit-tasks nvidia --out "$TASK_FILE"
  if build_cmd; then
    echo "eval-set (rerun once if the exit is nonzero):"
    show "${CMD[@]}"
    echo "report (after the eval-set, also after a failed one):"
    show "${REPORT_CMD[@]}"
  else
    exit 1
  fi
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

mkdir -p "$LOG_ROOT" "$TASK_DIR" "$LOG_DIR" "$ARP_GUARD_STATE_DIR" || exit 1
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

echo "G1 report: start $(date '+%H:%M:%S')"
"${REPORT_CMD[@]}"
report_rc=$?
echo "G1 report finished with exit $report_rc at $(date '+%H:%M:%S')"
if [ "$rc" -eq 0 ] && [ "$report_rc" -ne 0 ]; then
  rc="$report_rc"
fi
exit "$rc"
