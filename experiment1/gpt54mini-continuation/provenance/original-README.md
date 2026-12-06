# Run Experiment 1 with GPT-5.4-mini

On Gardenia's existing Mac workspace, paste this into Terminal:

```zsh
zsh "/Users/gardenialiu/.codex/.chatgpt-projects/g-p-6aa70a12e9308191a7e9e16212c7b74b/output/e1-gpt54mini/run.command"
```

This uses the existing negotiation-memory-assistant/.venv and HUIT_API_KEY from that repository's .env (or the environment). It forces APP_MODE=live and HUIT_MODEL=gpt-5.4-mini only inside the process; it does not edit .env. No credentials are included in this package. If moved elsewhere, set E1_REPO_DIR to the existing repository directory before running.

## What runs

- Exactly the five held-out chat transcripts: 350, 878, 580, 599 and 814. Practice 428 is not rerun.
- Frozen ledger-v8 application files from E3 commit dbd31548604fad0217b57f2518f6cf4662f027b3, the same application source as the E2/E3 reruns. Inputs match the fixed E1 catalog and contain public chat only.
- Running ledger: one update per turn, including the full prefix and previous ledger; up to one bounded model repair after invalid output.
- Baseline: one independent model call per checkpoint, empty prior ledger, same prefix/model/prompt, deterministic cleanup and closure, no model repair. Invalid baseline checkpoints are recorded as failures, not empty correct predictions.
- Three checkpoints per transcript in each arm. A complete, successful run has 15 ledger snapshots and 15 baseline snapshots.
- 89 primary calls before any ledger repairs. Failed-update retries triggered by explicitly rerunning this command can add calls; all attempts remain logged.

No human annotation files or labels are read by this runner. It creates model outputs, not accuracy scores. The single-call baseline has a different repair and call budget from the ledger; report this difference in the paper.

## Saving, interruption and resuming

Results save automatically under this directory's results/ folder. The log is run.log. batch_status.json and plan.json record progress and settings. Each transcript's attempts/ folders retain raw model inputs, outputs, repairs, cached calls and errors; snapshots are saved at each checkpoint. Completed transcripts are not rerun.

If the connection fails or you interrupt the run, rerun the exact same command. Successful applied updates, including their repair calls, are replayed from saved raw outputs after exact input comparison; they do not make new API requests. The failed update itself can be retried with a new primary call, and its older attempts remain preserved. A file lock prevents two copies from running this batch simultaneously. Do not modify the frozen files between attempts.

An e1-gpt54mini-results.zip archive is updated after each completed or blocked transcript and at completion. It includes inputs, frozen code, settings, per-turn/model-call logs, prediction snapshots and failures; .env and credentials are excluded. Keep the full folder and send back that ZIP for scoring. Preserve the original earlier 4o runs separately.

Success prints `COMPLETED: ledger 15/15, baseline 15/15.` If it prints BLOCKED, rerun after resolving the connection/configuration problem. COMPLETED_WITH_BASELINE_FAILURES means the baseline returned an invalid checkpoint; it is not 30 valid snapshots. Those failures are retained for reporting and are not silently regenerated.

To check progress without model calls, append `--status` to the command. To verify imports, frozen hashes and all five prefix/checkpoint paths offline, append `--verify-only`.

The existing run_comparison adapter is copied into frozen_runtime. Its only compatibility change is importing e1_metadata.ledger_run_metadata because the older frozen provider predates that metadata helper. Model prompts, validation, cleanup and settlement closure are unchanged. manifest.json records exact hashes for the runner, adapter, inputs, application files and dependency lock. runtime-environment.json records actual installed dependency versions when execution starts.
