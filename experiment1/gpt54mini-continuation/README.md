# E1 continuation with recorded validation failures

Run on Gardenia's existing Mac workspace:

```zsh
zsh "/Users/gardenialiu/.codex/.chatgpt-projects/g-p-6aa70a12e9308191a7e9e16212c7b74b/output/e1-gpt54mini-continue/run.command"
```

This is a separately versioned continuation of the stopped GPT-5.4-mini E1 evaluation. The original `e1-gpt54mini` folder, failed attempts and manifest remain unchanged. The continuation uses the same five inputs, ledger-v8 prompt, model, application validator, deterministic cleanup and settlement closure. No human labels are read.

The runner now records an update that remains invalid after its one bounded repair, retains the previous valid ledger, and proceeds to the next utterance. It does not repair the model's meaning by hand, relax validation, or silently claim the failed update succeeded. A later valid update can revise the ledger from the full prefix as usual. At a checkpoint after a failed update, the snapshot explicitly records `update_succeeded: false`, the last successfully processed turn, and prior failed update IDs. These stale displayed states remain visible for later accuracy scoring; report update failures alongside extraction metrics.

The original first attempt's 10 raw model responses are seeded here, including the two rejected turn-8 responses. Exact input comparisons guard every reused response. That failure is replayed and logged, not purchased again. All original attempts, including later repeated validation failures and the connection failure, are retained in `provenance/`. Never count those extra retry calls as part of a controlled single-pass call budget.

The baseline remains one independent call per checkpoint, with the original deterministic cleanup and no model repair. Invalid baseline checkpoints are logged and omitted; they are not replaced with successful empty predictions. Network/API failures still stop safely, and rerunning this new command resumes from logged successes and logged validation failures without paying for them again. Do not run the old command alongside this one; the new runner also respects the old batch's lock.

Results save in this folder's `results/`. Per-transcript output includes `ledger_predictions.json`, `baseline_predictions.json`, `ledger_failures.json`, `baseline_failures.json`, `requests.jsonl`, raw model-call journals and settings. The full `e1-gpt54mini-results.zip` is refreshed on completion or interruption. It contains the frozen code, original provenance and current results, never `.env` or credentials.

Because the known turn-8 failure is preserved, the expected terminal completion is `COMPLETED_WITH_VALIDATION_FAILURES`, followed by the ledger/baseline checkpoint counts and the number of rejected ledger updates. That means execution finished with recorded model failures. It does not mean every prediction is correct. A baseline validation failure can leave fewer than 15 baseline snapshots; its missing checkpoint must remain explicit in reporting.

This runner revision must be identified separately in the paper. Do not merge it invisibly with the original aborting runner or claim that the validation failure was fixed by the model. The modification is confined to evaluation failure recording and continuation; all application files remain byte-identical to the original frozen files. `manifest.json` hashes the revised adapter, runner, inputs and provenance. `provenance/policy.json` documents the choice.

Offline checks:

```zsh
zsh "/Users/gardenialiu/.codex/.chatgpt-projects/g-p-6aa70a12e9308191a7e9e16212c7b74b/output/e1-gpt54mini-continue/run.command" --verify-only
```

The offline tests replay the actual saved failure, verify that turn 9 receives the unchanged valid turn-7 ledger, verify stale checkpoint flags and later recovery, and exercise interruption/resume across all five dialogues. They make no gateway requests.
