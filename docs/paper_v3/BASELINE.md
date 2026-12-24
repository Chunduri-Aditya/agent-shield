# Baseline before paper v3

State of the checks of draft 4 at the base commit `60a7f34`, recorded on 2026-12-09 before any
change of the branch `paper/v3`. A later slice must leave each of these results as it is.

Update of 2026-12-10: by the author's word, rows D70 to D80 were appended to
`docs/paper_v2/DECISIONS.md`. Lines 1 to 111 of that file keep the hash below.

Update of 2026-12-23: the wording of three rows of `docs/paper_v2/DECISIONS.md` was shortened and no
decision changed, so lines 1 to 111 no longer keep the hash below. In `docs/paper_v2/PAPER_V2.md` the
line numbers of the `README.md` quotes moved with the README. `results/paper_v2/PAPER_V2.numbers.json`
was built again: two source hashes changed and no value did. So the three hashes below are those of
2026-12-09, and none of the three files keeps its hash today.

## How the checks ran

- The interpreter is `.venv/bin/python` of the checkout. `uv run` does not start in the sandbox of
  the session that recorded this file, because uv cannot open a marker file of its cache there. The
  venv holds the versions that `uv.lock` pins for inspect-ai (0.3.278), inspect-evals (0.9.0),
  deepdiff (9.0.0), pytest (9.0.3) and pydantic (2.13.2).
- pytest ran with `--ignore=.env`. The sandbox denies each read of `.env`, and without the flag the
  collection of the repository root stops before any test.
- The quote check is the script `check_quotes.py` of the review folder outside the repository.
  Slice d brings it into the repository.
- Not run: the full test suite and the PDF build. Both need the author's terminal.

## Outputs

```text
$ python -m scripts.v2.paper_v2_numbers check
results/paper_v2/PAPER_V2.numbers.json matches a fresh build: 1717 values from 18 sources; the assessed list matches docs/research/literature
exit=0

$ python -m scripts.multimodal_injection.paper_numbers --numbers results/paper_v2/PAPER_V2.numbers.json check docs/paper_v2/PAPER_V2.md
970 marked values match the numbers file
exit=0

$ python check_quotes.py docs/paper_v2/PAPER_V2.md --lib docs/research/literature --repo .
quotes 202, ok 202, miss 0; cited ids 37, missing 0; unmarked quotes 0
exit=0

$ python -m scripts.v2.paper_v2_page --check
OK: site/paper_v2.html matches a fresh build
exit=0

$ python -m scripts.v2.format_survey check
OK: results/paper_v2/FORMAT_SURVEY.numbers.json and docs/paper_v2/FORMAT_SURVEY.md match a fresh build
exit=0

$ python -m scripts.v2.paper_v2_refs check
OK: the arXiv entries of docs/paper_v2/PAPER_V2.md match the library
exit=0

$ python -m pytest --ignore=.env tests/test_paper_v2_tex.py tests/test_paper_v2_refs.py tests/test_format_survey.py tests/test_public_claims.py tests/test_paper_v2_page.py tests/test_paper_numbers.py
263 passed in 1.91s

$ python -m pytest --ignore=.env tests/test_paper_v2_numbers.py tests/test_s1_event_intervals.py tests/test_agentdojo_results.py tests/test_agentdojo_record.py tests/test_tr_map.py tests/test_s1_frozen_hashes.py
273 passed, 1 warning in 28.99s
```

The paths of the first output are shortened here to paths inside the checkout.

## Hashes of the protected records

```text
sha256 (first 16 characters)
3ba233a092e51f95  docs/paper_v2/PAPER_V2.md
bd063bdc7c23b9c9  docs/paper_v2/DECISIONS.md
41c11bfe71ccab14  results/paper_v2/PAPER_V2.numbers.json
```

The number check of draft 4 parses the sealed file `docs/paper_v2/tr_map/sealed/codes_v3.jsonl` in
memory, as it did in each earlier run. It prints counts only.
