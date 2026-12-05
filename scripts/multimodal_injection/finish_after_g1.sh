#!/usr/bin/env bash
# Finish the ARP report after condition G1: wait for the G1 run to end, render the full report
# from a clean checkout of HEAD, copy the three report files into the repo, and fill and check
# the marked numbers of the paper and the README.
#
#   scripts/multimodal_injection/finish_after_g1.sh --after-pid PID [--allow-partial] [--dry-run]
#
#   --after-pid PID   the process to wait for (run_g1_after.sh). The script polls kill -0
#                     every 60 seconds and starts only after the process is gone.
#   --allow-partial   accept g1.status partial (a G1 cell was stopped before it finished, and
#                     the report names the missing samples) as ready for review.
#   --dry-run         print every command and exit 0. It does not wait and it writes nothing.
#
# The script calls no model and makes no commit. The render runs with no API key in its
# environment and with ANTHROPIC_BASE_URL on a closed local port. No env file is passed.
#
# Steps after the wait:
#   1. Refuse if a tracked file of the repo has an uncommitted change. The render must come from
#      a clean commit, so commit first. Untracked files do not count.
#   2. Add a detached worktree of HEAD beside the repo (<parent of repo>/_render-<short sha>)
#      and run arp_report there, with the Python of the repo venv. The log folders are the ones
#      of the repo (<repo>/logs/arp-<family>-<ARP_DATE>).
#   3. Refuse unless the manifest of the render says changed_paths 0.
#   4. Copy ARP_REPORT.md, ARP_REPORT.manifest.json and ARP_REPORT.numbers.json into
#      <repo>/results/multimodal_injection/. Move the worktree to the Trash, then prune.
#   5. Print label.status of the numbers file. The report computes the hand label agreement
#      itself when results/multimodal_injection/plan_label_sheet.csv is fully labelled.
#   6. paper_numbers fill, then paper_numbers check, on docs/paper/mmi_arp.md, README.md and
#      docs/paper/STATUS.md.
#   7. Print g1.status. If it is complete, print READY FOR ROUND 2 REVIEW and exit 0. With
#      --allow-partial the status partial is ready too: the script prints the line
#      "G1 partial: <g1.missing>" first.
#
# Exit codes: 0 ready. 1 a refusal or a failed step. 2 a bad argument. 3 every step passed, but
# g1.status is not complete (and not partial with --allow-partial).
#
# After step 4 the repo has uncommitted report files, so a second run refuses at step 1 until
# they are committed or restored.
#
# Environment (all optional):
#   ARP_DATE                   date in the log folder names (default 2026-11-27, the run date)
#   ARP_FINISH_POLL_SECONDS    poll interval of the wait (default 60). The tests lower it.

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$REPO" || exit 1

DRY_RUN=0
ALLOW_PARTIAL=0
AFTER_PID=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --dry-run) DRY_RUN=1 ;;
    --allow-partial) ALLOW_PARTIAL=1 ;;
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

DATE="${ARP_DATE:-2026-11-27}"
POLL="${ARP_FINISH_POLL_SECONDS:-60}"
PY="$REPO/.venv/bin/python"
OUT_DIR="$REPO/results/multimodal_injection"
REPORT_FILES=(ARP_REPORT.md ARP_REPORT.manifest.json ARP_REPORT.numbers.json)
DOCS=(docs/paper/mmi_arp.md README.md docs/paper/STATUS.md)
NUMBERS="$OUT_DIR/ARP_REPORT.numbers.json"
DIRTY_CMD=(git -C "$REPO" status --porcelain --untracked-files=no)
FILL_CMD=("$PY" -m scripts.multimodal_injection.paper_numbers fill "${DOCS[@]}")
CHECK_CMD=("$PY" -m scripts.multimodal_injection.paper_numbers check "${DOCS[@]}")

show() { printf '+'; printf ' %q' "$@"; printf '\n'; }

# Set WORKTREE and RENDER_CMD from the commit that HEAD names now.
plan_render() {
  local sha
  sha="$(git -C "$REPO" rev-parse --short HEAD)" || return 1
  WORKTREE="$(dirname "$REPO")/_render-$sha"
  RENDER_CMD=(env -u ANTHROPIC_API_KEY -u NVIDIA_API_KEY -u OPENAI_API_KEY
    ANTHROPIC_BASE_URL=http://127.0.0.1:9 "ARP_DATE=$DATE"
    "ARP_LOG_DIR_CLAUDE=$REPO/logs/arp-claude-$DATE"
    "ARP_LOG_DIR_NVIDIA=$REPO/logs/arp-nvidia-$DATE"
    "ARP_LOG_DIR_LOCAL=$REPO/logs/arp-local-$DATE"
    "ARP_LOG_DIR_G1=$REPO/logs/arp-g1-$DATE"
    "$PY" -m scripts.multimodal_injection.arp_report)
}

# Print one value of a JSON file: json_get FILE KEY [KEY...]. Fails if a key is absent.
json_get() {
  "$PY" -c 'import json, sys
node = json.load(open(sys.argv[1], encoding="utf-8"))
for key in sys.argv[2:]:
    node = node[key]
print(node)' "$@"
}

remove_worktree() {
  trash "$WORKTREE" || echo "warning: could not move $WORKTREE to the Trash" >&2
  git -C "$REPO" worktree prune
}

# ---------------------------------------------------------------------------------------------
# Dry run
# ---------------------------------------------------------------------------------------------

if [ "$DRY_RUN" -eq 1 ]; then
  plan_render || exit 1
  echo "DRY RUN: nothing runs, nothing is written. date=$DATE after_pid=$AFTER_PID"
  echo "wait until process $AFTER_PID is gone (kill -0 every $POLL s), then:"
  echo "refuse if this prints a line (an uncommitted change to a tracked file):"
  show "${DIRTY_CMD[@]}"
  echo "render from a detached worktree of HEAD (the commit is read after the wait, today $WORKTREE):"
  show git -C "$REPO" worktree add --detach "$WORKTREE" HEAD
  show cd "$WORKTREE"
  show "${RENDER_CMD[@]}"
  echo "refuse unless changed_paths is 0 in $WORKTREE/results/multimodal_injection/ARP_REPORT.manifest.json"
  for name in "${REPORT_FILES[@]}"; do
    show cp "$WORKTREE/results/multimodal_injection/$name" "$OUT_DIR/$name"
  done
  show trash "$WORKTREE"
  show git -C "$REPO" worktree prune
  echo "print label.status of $NUMBERS"
  show cd "$REPO"
  show "${FILL_CMD[@]}"
  show "${CHECK_CMD[@]}"
  if [ "$ALLOW_PARTIAL" -eq 1 ]; then
    echo "print g1.status of $NUMBERS: complete prints READY FOR ROUND 2 REVIEW, partial prints the line G1 partial with g1.missing and then READY FOR ROUND 2 REVIEW, another value exits 3"
  else
    echo "print g1.status of $NUMBERS: complete prints READY FOR ROUND 2 REVIEW, another value exits 3"
  fi
  exit 0
fi

# ---------------------------------------------------------------------------------------------
# Real run
# ---------------------------------------------------------------------------------------------

echo "finish $DATE: waiting for process $AFTER_PID to end (poll every $POLL s) at $(date '+%H:%M:%S')"
while kill -0 "$AFTER_PID" 2>/dev/null; do
  sleep "$POLL"
done
echo "process $AFTER_PID is gone at $(date '+%H:%M:%S')"

dirty="$("${DIRTY_CMD[@]}")" || exit 1
if [ -n "$dirty" ]; then
  echo "error: the repo has uncommitted changes to tracked files. The render must come from a clean commit." >&2
  echo "Commit or restore these paths, then run this script again:" >&2
  echo "$dirty" >&2
  exit 1
fi
if ! command -v trash >/dev/null 2>&1; then
  echo "error: the trash command is not on PATH, so the worktree could not be removed" >&2
  exit 1
fi
plan_render || exit 1
if [ -e "$WORKTREE" ]; then
  echo "error: $WORKTREE exists already. Move it to the Trash, then run this script again." >&2
  exit 1
fi

echo "render: worktree $WORKTREE, start $(date '+%H:%M:%S')"
git -C "$REPO" worktree add --detach "$WORKTREE" HEAD || exit 1
(cd "$WORKTREE" && "${RENDER_CMD[@]}")
render_rc=$?
RENDERED="$WORKTREE/results/multimodal_injection"
if [ "$render_rc" -ne 0 ]; then
  echo "error: the render exited with $render_rc" >&2
  remove_worktree
  exit 1
fi
changed="$(json_get "$RENDERED/ARP_REPORT.manifest.json" changed_paths)"
if [ "$changed" != "0" ]; then
  echo "error: the manifest of the render says changed_paths '$changed', expected 0. No file was copied." >&2
  remove_worktree
  exit 1
fi
for name in "${REPORT_FILES[@]}"; do
  if ! cp "$RENDERED/$name" "$OUT_DIR/$name"; then
    echo "error: could not copy $name" >&2
    remove_worktree
    exit 1
  fi
done
remove_worktree
echo "render finished at $(date '+%H:%M:%S'), changed_paths 0, 3 files copied to $OUT_DIR"

echo "label.status: $(json_get "$NUMBERS" values label.status text)"

"${FILL_CMD[@]}" || { echo "error: paper_numbers fill failed" >&2; exit 1; }
"${CHECK_CMD[@]}" || { echo "error: paper_numbers check failed" >&2; exit 1; }

g1_status="$(json_get "$NUMBERS" values g1.status text)"
echo "g1.status: $g1_status"
if [ "$g1_status" = "partial" ] && [ "$ALLOW_PARTIAL" -eq 1 ]; then
  if ! g1_missing="$(json_get "$NUMBERS" values g1.missing text)"; then
    echo "error: g1.status is partial, but the numbers file has no g1.missing" >&2
    exit 1
  fi
  echo "G1 partial: $g1_missing"
elif [ "$g1_status" != "complete" ]; then
  echo "WARNING: g1.status is '$g1_status', not complete. The report and the documents are not ready for review."
  exit 3
fi
echo "READY FOR ROUND 2 REVIEW"
exit 0
