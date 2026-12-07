#!/usr/bin/env bash
# Saves what `ollama list` shows for each local tag, the name, the id and the size, as one tab
# separated line under a header, to ollama_models_20261206.tsv in the folder above the repo, which
# is outside git. It runs `ollama list` and nothing else.
#
# It refuses with exit 2 when the file exists, because it never overwrites a record, when
# `ollama list` fails, and when the header of `ollama list` is not NAME, ID, SIZE, MODIFIED.

set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$(dirname "$REPO")/ollama_models_20261206.tsv"

refuse() {
  echo "refused: $*" >&2
  exit 2
}

[ ! -e "$OUT" ] || refuse "$OUT exists. This script never overwrites a record."
LIST=$(ollama list) || refuse "ollama list failed with exit $?. Start the Ollama app and try again."
HEADER=$(printf '%s\n' "$LIST" | head -n 1)
case "$HEADER" in
  NAME*ID*SIZE*MODIFIED*) ;;
  *) refuse "ollama list printed an unknown header: $HEADER" ;;
esac
# SIZE is a number and a unit, such as 4.9 GB, so it spans two fields.
TSV=$(printf '%s\n' "$LIST" | awk 'BEGIN { OFS = "\t"; print "name", "id", "size" }
  NR > 1 && NF > 0 { size = $3; if ($4 ~ /^[KMGT]?B$/) size = size " " $4; print $1, $2, size }')
(set -C && printf '%s\n' "$TSV" >"$OUT") || refuse "cannot write $OUT"
echo "wrote $OUT"
