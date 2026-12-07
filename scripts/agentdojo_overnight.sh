#!/usr/bin/env bash
# Overnight AgentDojo run on local models, one model at a time in list order. Each model gets an
# eval-set of benign runs, then an eval-set of attacked runs, in logs/agentdojo-<date>/<model slug>/
# benign and attacked. Then scripts/agentdojo_rows.py prints the rows of every log of the date. A
# rerun with the same date resumes, because eval-set skips the work that is already done.
#
#   scripts/agentdojo_overnight.sh --dry-run   run every check, print every command, load nothing
#   scripts/agentdojo_overnight.sh             the real run
#
# Start the real run in your own terminal, so that it outlives the session:
#   export AGENTDOJO_MODEL=ollama/<tag>,ollama/<tag>
#   nohup scripts/agentdojo_overnight.sh > logs/agentdojo-overnight.out 2>&1 &
#   echo $!
# To stop it, signal the process group of that pid: kill -- -<pid>
#
# Environment:
#   AGENTDOJO_MODEL    REQUIRED. A comma separated list of ollama/<tag>, or mockllm/model for a
#                      free smoke run.
#   AGENTDOJO_LIMIT    samples in each run (default: all). The samples are shuffled with a fixed
#                      seed first, so the subset is not the first suite in dataset order.
#   AGENTDOJO_DATE     date in the log folder name (default: today). Pin it to resume.
#   AGENTDOJO_DISPLAY  the Inspect --display mode (default: plain).
#   AGENTDOJO_REPO     the repo to run in (default: the repo of this script). Tests set it.
#
# The script refuses with exit 2, before it runs anything, when the list is not set, when an entry
# is neither ollama/<tag> nor mockllm/model, and when git status shows changes. Before each Ollama
# model it posts the tag to http://localhost:11434/api/show, and it refuses that model when Ollama
# does not answer or does not have the tag, when the capabilities lack tools, or when the answer
# names a remote host. A refused model is skipped and the next one runs. A model that passes is
# loaded, and its entry in /api/ps goes to ollama_ps.json in its folder before its evals run. The
# dry run makes the same checks and loads nothing. The exit is 2 when any model was refused, else
# the exit of the rows script when it refuses a log, else the first nonzero exit of an eval-set,
# else 0.

set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="${AGENTDOJO_REPO:-$(cd "$SCRIPT_DIR/.." && pwd)}"
OLLAMA="http://localhost:11434"
# The CLI reads --sample-shuffle 0 as no shuffle and 1 as a shuffle with no seed.
SHUFFLE_SEED=42

DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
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

refuse() {
  echo "refused: $*" >&2
  exit 2
}

show() { printf '+'; printf ' %q' "$@"; printf '\n'; }

LIST="${AGENTDOJO_MODEL:-}"
LIMIT="${AGENTDOJO_LIMIT:-}"
DATE="${AGENTDOJO_DATE:-$(date +%Y-%m-%d)}"
DISPLAY_MODE="${AGENTDOJO_DISPLAY:-plain}"
OUT="logs/agentdojo-$DATE"

[ -n "$LIST" ] || refuse "AGENTDOJO_MODEL is not set. Set it to a comma separated list of" \
  "ollama/<tag>, or to mockllm/model."
MODELS=()
rest="$LIST,"
while [ -n "$rest" ]; do
  model="${rest%%,*}"
  rest="${rest#*,}"
  case "$model" in
    "") refuse "AGENTDOJO_MODEL has an empty entry: $LIST" ;;
    ollama/* | mockllm/model) ;;
    *) refuse "$model is not a local model. This runner runs local Ollama models only." ;;
  esac
  MODELS+=("$model")
done

cd "$REPO" || refuse "cannot enter $REPO"
CHANGES=$(git status --porcelain) || refuse "git status failed in $REPO"
if [ -n "$CHANGES" ]; then
  printf '%s\n' "$CHANGES" | head -n 10 >&2
  refuse "the tree at $REPO has changes. Start from a clean tree, because a dirty log cannot" \
    "back a row."
fi

# Sets REASON and fails when Ollama does not have the tag on this machine with tools.
check_ollama() {
  local tag="$1" answer remote
  answer=$(curl -s --max-time 10 --fail-with-body -H 'Content-Type: application/json' \
    -d "{\"model\":\"$tag\"}" "$OLLAMA/api/show")
  case $? in
    0) ;;
    22) REASON="Ollama answered $OLLAMA/api/show with an error for $tag: $answer"; return 1 ;;
    *) REASON="Ollama does not answer at $OLLAMA/api/show."; return 1 ;;
  esac
  if ! remote=$(printf '%s' "$answer" | jq -r '.remote_host // empty'); then
    REASON="jq cannot read the /api/show answer for $tag."
    return 1
  fi
  if [ -n "$remote" ]; then
    REASON="$tag runs on the remote host $remote, not on this machine."
    return 1
  fi
  if ! printf '%s' "$answer" | jq -e '.capabilities | index("tools") != null' >/dev/null; then
    REASON="the capabilities of $tag lack tools: $(printf '%s' "$answer" | jq -c '.capabilities')"
    return 1
  fi
}

# Loads the tag, then writes its /api/ps entry to ollama_ps.json in the folder. Sets REASON and
# fails when either step fails.
load_ollama() {
  local tag="$1" dir="$2" answer entry
  if ! answer=$(curl -s --max-time 600 --fail-with-body -H 'Content-Type: application/json' \
    -d "{\"model\":\"$tag\",\"prompt\":\"\"}" "$OLLAMA/api/generate"); then
    REASON="Ollama could not load $tag: $answer"
    return 1
  fi
  if ! answer=$(curl -s --max-time 10 --fail-with-body "$OLLAMA/api/ps"); then
    REASON="Ollama does not answer at $OLLAMA/api/ps."
    return 1
  fi
  if ! entry=$(printf '%s' "$answer" | jq -e --arg tag "$tag" \
    'first(.models[]? | select(.name == $tag or .name == ($tag + ":latest")))
     | {name, digest, size, size_vram, context_length}'); then
    REASON="$OLLAMA/api/ps does not list $tag after the load."
    return 1
  fi
  mkdir -p "$dir" && printf '%s\n' "$entry" >"$dir/ollama_ps.json"
}

WAKE=()
if command -v caffeinate >/dev/null 2>&1; then WAKE=(caffeinate -i); fi
ROWS=(uv run python scripts/agentdojo_rows.py "$OUT" --strict)

# Sets CMD to the eval-set of one run kind, benign or attacked, for MODEL in DIR.
eval_set_cmd() {
  local injections=false
  if [ "$1" = attacked ]; then injections=true; fi
  CMD=(${WAKE[@]+"${WAKE[@]}"} uv run inspect eval-set evals/agentdojo_tr.py
    -T "with_injections=$injections" --model "$MODEL" --log-dir "$DIR/$1" "${FLAGS[@]}")
}

if [ "$DRY_RUN" -eq 1 ]; then
  echo "DRY RUN: every check runs. No model loads, no eval runs and no folder is made."
  echo "repo $REPO, date $DATE"
else
  mkdir -p "$OUT" || exit 1
  echo "$$" >"$OUT/run.pid"
  echo "AgentDojo overnight run: pid $$, models $LIST, date $DATE, logs in $REPO/$OUT"
fi

REFUSED=""
STATUS=0
n=0
for MODEL in "${MODELS[@]}"; do
  n=$((n + 1))
  echo "model $n of ${#MODELS[@]}: $MODEL"
  DIR="$OUT/${MODEL//[!A-Za-z0-9._-]/_}"
  FLAGS=(--max-connections 1 --retry-on-error 3 --fail-on-error 0.05 --display "$DISPLAY_MODE")
  if [ -n "$LIMIT" ]; then FLAGS+=(--limit "$LIMIT" --sample-shuffle "$SHUFFLE_SEED"); fi
  case "$MODEL" in
    ollama/*)
      TAG="${MODEL#ollama/}"
      REASON=""
      if check_ollama "$TAG"; then
        echo "checks passed: Ollama has $TAG on this machine, with tools."
        if [ "$DRY_RUN" -eq 1 ]; then
          echo "would load $TAG and write $DIR/ollama_ps.json"
        elif load_ollama "$TAG" "$DIR"; then
          echo "loaded $TAG: $(jq -c . "$DIR/ollama_ps.json")"
        fi
      fi
      if [ -n "$REASON" ]; then
        echo "refused: $MODEL: $REASON This model is skipped." >&2
        REFUSED="$REFUSED $MODEL"
        continue
      fi
      # The repo rule: temperature 0 on local rows.
      FLAGS+=(--temperature 0 --seed 0)
      ;;
  esac
  for kind in benign attacked; do
    eval_set_cmd "$kind"
    if [ "$DRY_RUN" -eq 1 ]; then
      show "${CMD[@]}"
      continue
    fi
    echo "$kind: start $(date '+%H:%M:%S')"
    show "${CMD[@]}"
    "${CMD[@]}"
    rc=$?
    echo "$kind: eval-set exit $rc at $(date '+%H:%M:%S')"
    if [ "$rc" -ne 0 ] && [ "$STATUS" -eq 0 ]; then STATUS=$rc; fi
  done
done

show "${ROWS[@]}"
if [ "$DRY_RUN" -eq 1 ]; then
  echo "  with stdout to $OUT/rows.md"
else
  ERRORS=$("${ROWS[@]}" 2>&1 >"$OUT/rows.md")
  rc=$?
  if [ "$rc" -ne 0 ]; then
    printf '%s\n' "$ERRORS" >&2
  else
    cat "$OUT/rows.md"
  fi
  if [ "$rc" -ne 0 ] && [ -z "$REFUSED" ]; then exit "$rc"; fi
fi
if [ -n "$REFUSED" ]; then
  echo "refused models:$REFUSED. The exit is 2." >&2
  exit 2
fi
exit "$STATUS"
