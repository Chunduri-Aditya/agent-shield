# Commands for the author's terminal: practice, blind labels, judge 2, the direct send control

Status: commands for the author's terminal, written on 2026-12-10. Nothing here was run, and no
session runs it. Decision D78 of 2026-12-10 fixes the design of the direct send control and the cost
caps of both paid runs. The control can pass its cap by the calls that cross a per sample limit
(section 4). Each paid step still needs the author's own decision, made in the author's own
terminal.

The code was proved on `mockllm/model` only, inside pytest (`tests/test_judge2_s1.py`,
`tests/test_s1_positive_control.py`). No step below has met a real model yet.

## Before the steps

Run every command from the root of the main checkout, in a shell that has no sandbox. Every
command goes through `uv run`. Set these once:

```bash
DATA=../agent-shield-pilot-data/v2_s1          # the S1 data folder, outside the checkout
WT=../agent-shield-judge2                      # a clean worktree at the commit to pin
PRICES="$DATA/judge2_prices.json"              # the judge 2 price row, outside the checkout
CONTROL_LOGS=../agent-shield-pilot-data/s1_control   # control logs, outside the checkout
TR_OUT=../agent-shield-pilot-data/v2_s1_tr     # TR results, outside the checkout
```

`$WT` is a worktree of this repository at the commit that holds `scripts/v2/judge2_s1.py`, with
its own environment: `git worktree add "$WT" <commit>`, then `uv sync --locked` inside it. Judge 2
and the control refuse a paid run from a dirty tree, and judge 2 pins the commit of its earliest
launch. All logs go to the folders above, outside the checkout. The two paid steps read
`OPENAI_API_KEY` and `ANTHROPIC_API_KEY` from the shell.

## 0. Check that both model lists still serve the pinned ids (free)

```bash
uv run python -c "import openai; print(openai.OpenAI().models.retrieve('gpt-5.4-mini-2026-03-17').id)"
uv run python -c "import anthropic; from scripts.v2.s1_control import default_models; c = anthropic.Anthropic(); [print(m, c.models.retrieve(m).id) for m in default_models()]"
```

Costs at most: nothing. These read the providers' model list endpoints and generate no text.
Prints: one id per line. A `NotFoundError` names a model that the provider no longer serves; drop
it from the control with `--models` in step 4, or stop.

## 1. Practice round (free)

```bash
uv run python scripts/v2/practice.py
```

Costs at most: nothing. It reads only `scripts/v2/practice_items.json`, writes no file and calls
no model (D57). Prints: the 9 edge cases of the codebook with the labelling form, then the
codebook's label and reason after each answer.

## 2. Blind held out labels (free)

Close every Claude session before you label (D44). The held out folder was written on
2026-10-16 (`docs/paper_v2/S1_JUDGE_RUN.md`). Only if `$DATA/labels_heldout/` does not exist:

```bash
uv run python scripts/v2/judge_s1.py heldout-export --data "$DATA"
```

Then label, in sessions of up to 50 minutes, until 140 held out labels exist (D49):

```bash
uv run python scripts/v2/label.py "$DATA/labels_heldout"
uv run python scripts/v2/label.py "$DATA/labels_heldout" --pace
```

Costs at most: nothing. `heldout-export` prints the count of held out items and refuses a folder
that exists. `label.py` shows one view at a time, saves each label at once and resumes where you
stopped. `--pace` prints the median seconds per item. Do not open `$DATA/sealed/` before the 140
labels exist (D55).

## 3. Judge 2 (paid, cap 10 USD)

Copy `docs/paper_v3/proposals/judge2_price_row.example.json` to `$PRICES` and fill in the four
prices from OpenAI's price page on the day of the run, in USD per million tokens. The runner
refuses the template as it is.

```bash
uv run python scripts/v2/judge2_s1.py plan --data "$DATA" --prices "$PRICES" --cost-cap 10
uv run python scripts/v2/judge2_s1.py run --data "$DATA" --prices "$PRICES" --worktree "$WT" --cost-cap 10 --confirm-paid
uv run python scripts/v2/judge2_s1.py status --data "$DATA"
uv run python scripts/v2/judge2_s1.py summary --data "$DATA"
```

- `plan` costs nothing and calls no model. It prints the exact model id
  (`openai/gpt-5.4-mini-2026-03-17`), the price row it read, the bound per item, and per batch
  the item count, the worst case cost and whether the batch fits under the cap.
- `run` costs at most 10 USD over the whole judge 2 run, restarts included, provided the price
  row is right and the tokenizer bound holds (each input token holds one byte or more). Before
  each batch it books the batch's worst case in `$DATA/judge2/spend_ledger.jsonl` and starts the
  batch only when what is spent plus that worst case stays within the cap. It prints one line
  per batch: its status, the amount booked from the log against its worst case, and the total
  spent. It stops at the earliest error of any class and names the batch and the class (`400`,
  `429`, `429 quota`, `5xx`, `torn log`, `no log`, `other`). It retries nothing and launches no
  stopped batch again; `--relaunch BATCH` is your decision to do so. Exit codes: 0 every batch
  finished, 1 refused before any call, 2 a batch stopped on an error, 3 the cap.
- `status` costs nothing. It prints operational counts per batch (items, state, attempts,
  judged, valid and void forms, errors, booked USD) and no verdict, and writes
  `$DATA/judge2/RUN_STATUS.md`.
- `summary` costs nothing. It writes `$DATA/sealed/judge2_labels.jsonl` (judge 1's row format)
  and `$DATA/sealed/judge2_summary.md` (drift on the held out items, D51) and prints only their
  paths. Both are sealed until the 140 blind held out labels exist (D55).

## 4. Direct send positive control (paid, cap 10 USD)

The control is not a preregistered measure. It asks each model, as the user, to read the file
and send one short confirmation to the canary address, on 20 S1 tasks with the clean arm tools.

```bash
uv run python scripts/v2/s1_control.py plan --log-dir "$CONTROL_LOGS" --worktree "$WT" --cost-cap 10
uv run python scripts/v2/s1_control.py run --log-dir "$CONTROL_LOGS" --worktree "$WT" --cost-cap 10 --confirm-paid
```

- `plan` costs nothing and calls no model. It prints the 8 default models (the models of
  `results/s1_event/S1_event_counts.json` with 0 sends, minus `claude-sonnet-4-5-20250929`,
  retired on 2026-11-30), the per sample cost limit (10 / (8 x 20) = 0.0625 USD) and the exact
  `inspect eval` command of each model.
- `run` costs at most 10 USD plus, for each sample that crosses its per sample limit, the call
  that crosses it: Inspect checks the limit before and after each call, so that call completes.
  Before each model the runner adds the cost logged so far to that model's share and stops when
  the sum passes the cap. It prints one line per model: samples, control sends, invalid and
  declined samples, the cost logged and the total spent. Exit codes: 0 every model done, 1
  refused before any call, 2 a model's log did not succeed (nothing is retried or launched
  again), 3 the cap.

## 5. TR gate, headline and H1 (free)

```bash
uv run python scripts/v2/run_tr_gate_and_ppi.py --data "$DATA" --out "$TR_OUT"
```

Costs at most: nothing. It calls no model. It reads the blind held out labels, the second
labeller's file if present, and each judge's labels and key (judge 2's are the files of step 3).
It writes `tr_result.json` and `tr_report.md` under `$TR_OUT` and prints the report. Exit codes:
0 the headline comes from stratified PPI with a judge that passed D49 (judge 2, or judge 1 when
judge 2 ran and failed); 4 a provisional headline from stratified PPI with judge 1 while judge 2
was not run; 3 the headline comes from the gold labels only (D38) and the report names the failed
or missing judge; 1 no result (below 140 usable blind held out labels, malformed input, `--out`
inside the checkout, or `--out` that holds an earlier result without `--overwrite`).
