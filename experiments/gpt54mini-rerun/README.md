# GPT-5.4-mini reruns: all nine jobs completed

The launcher runs E2 and E3 against the frozen ledger-v8 application, with the requested model name `gpt-5.4-mini`. These are new experiments; no existing gpt-4o-mini output is changed.

- E2: 12 cases × 3 repeats. Source commit e5aee857d5ca6d34655bf92339b0f0c619cfdbb5. The original clean/corrupted procedure, comma-insensitive matching, contamination checks, and app error retry policy are unchanged. Accented names remain unchanged; there is no ASCII variant in the main run. Agreement-level scores remain upper bounds on the stricter recovery definition, pending human review.
- E3: 15 short and 6 long cases × 3 repeats × both systems. Source commit dbd31548604fad0217b57f2518f6cf4662f027b3. Ledger and baseline both retain the single validation-repair opportunity. Final review is disabled. Auto-scores and human review remain separate.
- E1 and reserved CaSiNo dialogues are excluded from this launcher. No Simulation 5 session is replayed.

All 54 copied source and fixture files have been verified against their pinned Git blob hashes. The two app directories are identical; experiment-specific helpers remain separate. No source in the original checkout or under `sources/` is modified. The manifest identifies the source commits; the frozen runners' `code_commit` may be null because these directories are exported snapshots, not Git checkouts.

## Start

On the current computer, double-click `run.command`, or run this from a normal network-enabled terminal:

```sh
zsh "/Users/gardenialiu/.codex/.chatgpt-projects/g-p-6aa70a12e9308191a7e9e16212c7b74b/output/gpt54mini-rerun/run.command"
```

The launcher uses the existing repository's Python environment and reads its `.env` only into process memory. It sets the model for these processes without editing that file. No API key is included in this package. To use another machine, install the frozen requirements, provide an existing credential file, and run `python3 run_experiments.py --run --credentials /path/to/.env`.

Without `--run`, the Python launcher checks source hashes, fixture counts, app imports, and creation of empty sessions without making model calls. `--summarize` aggregates completed jobs without model calls.

Jobs run sequentially. Successful jobs have a completion marker and are skipped on subsequent launches. Interrupted or partial jobs are preserved and require review before any new attempt; the launcher never silently retries an entire experiment. The frozen E2 runner's original update retry policy remains active. Logs and per-turn snapshots are retained. Do not interpret a partial summary as the completed evaluation.

## Completed runs and paper status

All nine authorized jobs finished on November 26, 2026, after the user launched the prepared command in a network-enabled terminal. The raw summary reports all_jobs_completed=true. E3 tied at 41/63 automatic passes per system. E2 reached the agreement-level criterion in 24/24 planted runs, with 12/12 control runs retained. Human review remains pending. The runner made 200 additional E2 update retries and one corrupted continuation update still errored. See RESULTS-REVIEW.md for reporting details. The local LaTeX now reflects these reruns; compiler verification and Overleaf sync are blocked by app/browser connection failures.

The saved E1 run metadata inspected on November 26, 2026 records gpt-4o-mini / ledger-v8. The available batch statuses say blocked or verified without model calls, with scores unavailable and human labels not read. These records do not establish completion. The shared E1 folder has a calibration spreadsheet, but annotation completion was not established from metadata. Human annotation and adjudication need confirmation; do not claim they are finished.

Gardenia's existing Simulation 5 session metadata records gpt-5.4-mini / ledger-v8, so it does not need a model rerun. Chloe's historical session model is still unverified. Neither the current deployment configuration nor Gardenia's session establishes Chloe's model.

After all nine jobs finish: inspect processing errors and exclusions; review E2 issue states, collateral damage, replacement errors, and control fallbacks; review E3 automatic verdicts and per-turn failure mechanisms; then update the LaTeX with the actual results and caveats. No future score or improvement is assumed.
