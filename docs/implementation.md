# Implementation and rehearsal guide

## What is implemented

One local app per pair, with a shared screen, two manual speaker buttons (keyboard 1/2), transcript evidence, point corrections, separate agreement records, replay, and exports. Browser capture uses an AudioWorklet and encodes independently playable mono WAV segments. Switching speakers or reaching 15 seconds closes a segment; stopping flushes the remainder. Upload, transcription, and interpretation introduce additional latency.

The default **demo** provider creates provisional unresolved points from entered text. It is deliberately not a fake simulation of successful LLM reasoning. Use demo mode for interface/persistence tests only. Live interpretation calls the configured HUIT model. Live access, model IDs, accuracy, actual microphone capture, and classroom sound quality still require rehearsal.

## Setup on each laptop

1. Install Python 3.12+ and obtain the repository.
2. Run `./launch.command` and open http://127.0.0.1:8000 in a modern browser with microphone support.
3. For live mode, copy `.env.example` to `.env`, set `APP_MODE=live`, and enter your authorized HUIT key and model IDs. Restart the server after changes.
4. Test with a short permitted conversation before class. Audio/text are transmitted to HUIT. No account or network deployment is needed; the server binds to 127.0.0.1. For optional access from other laptops, see `docs/remote-access.md`.
5. Repeat the actual microphone and two-speaker check on every laptop.

`requirements-lock.txt` records the tested Python environment. Install it instead of requirements.txt when reproducing that environment exactly. Use `node --test tests/frontend_audio.test.cjs` for audio-encoding tests and `.venv/bin/python -m pytest` for backend/evaluation tests.

## Session data and refresh behavior

Each local `sessions/<id>/` folder contains metadata, atomic current `state.json`, transcript events, speaker/audio segment metadata, original model input/output events, full state snapshots, corrections, errors when applicable, and original WAV files. Exports include a readable transcript. Each replay creates a new session UUID with a link to its source; the implementation uses separate session folders rather than nested run folders.

Server files survive browser refresh and server restart. Recording itself stops on page reload and must be explicitly resumed. During capture, approximately one-second PCM chunks are written to IndexedDB; the unflushed fraction of a second can be lost on a crash. Pending WAV uploads stay there until the backend acknowledges saving them. Recovery requires the same browser profile and origin; clearing browser site data can erase chunks that have not reached the backend. Once uploaded, files no longer depend on browser storage.

A complete recording can be downloaded by concatenating compatible WAV segments. Pauses are omitted from this audio timeline. The ordered segments and original offsets are retained for tracing evidence. Different sample rates after a microphone change may prevent concatenation; individual recordings remain in the export.

## Processing and corrections

Successful model responses must have valid record types, known speakers, stable existing record IDs, and references to available utterances. Evidence shown to users is fetched from those exact transcript records rather than trusting generated quotation text. This verifies the citation target, not whether its content logically supports the conclusion.

From prompt `ledger-v5`, each point has `contests` (the other person's points it directly counters or answers) and each agreement has `point_ids` (the points it settles). Both must name points in the same output, and a point may only contest the other person's points. The screen uses them to pair contested points in one row and strike through settled ones. Sessions saved earlier have neither field, so the screen infers links from cited turns until the next analysis. If a link is still invalid after the one repair request, only that link is dropped; the raw output stays in the log.

The first implementation sends the complete available transcript prefix plus the current ledger for reliability; bounded-context optimization is deferred. API calls are serialized within a session. Later audio waits for earlier failed transcription to recover. A replay saves its remaining queue and can resume with Retry after failure. No later transcript turns are provided to earlier evaluation checkpoints.

Manual overrides remain separate from original outputs. They can influence live processing and are visibly marked. For model-only evaluation, replay without record overrides. Transcript replay uses the selected saved transcript including any text/speaker corrections; explicitly state that choice when comparing results.

## Evaluation commands

`python scripts/evaluate.py examples/evaluation.json` runs the synthetic scoring fixture.

`python scripts/run_comparison.py <session-folder>/state.json --output sessions/comparison-unique-name` runs the ledger progressively and direct baseline at one-third, two-thirds, and final boundaries. The same model, prompt definitions, context, and prefixes are used; the direct baseline starts with an empty record at each checkpoint. It does not read gold labels. Use `--allow-demo` only for pipeline checks, never report those as LLM accuracy.

A comparison output includes source transcript, settings, raw predictions, normalized checkpoint predictions, and a gold template. Follow `docs/evaluation.md` to combine annotated gold, each system's predictions, and independently reviewed matches for scoring. Separate recordings, synthetic variants, and development conversations. Never call many checkpoints independent negotiations.

## Sunday readiness gate

Verify microphone access, manual switches, 15-second boundaries, evidence, corrections, complete exports, interrupted-session restoration, and HUIT behavior on each laptop. Confirm the latest analyzed turn is visible and backlog does not continually grow. Freeze the tested commit before Monday. If live transcription fails, use explicitly manually entered text or replay, and describe that limitation in the presentation.

## Remaining operational limitations

- Actual HUIT requests have not been executed as part of automated testing; authorization and model support remain unverified.
- Transcription, interpretation, and speaker-button mistakes remain possible; measured accuracy requires human labels.
- Voice Memo file import and timestamp/speaker alignment are not yet exposed in the UI. Record with the app and optionally use a phone as backup.
- No automated data-retention/deletion UI. Session recordings stay locally until the owner removes them.
- The prototype is for trusted local laptop use, not internet hosting or multiple backend workers.
