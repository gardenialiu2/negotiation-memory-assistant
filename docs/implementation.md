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

## Transcript accuracy and speaker turns (ledger-v6)

- **English only.** Every transcription request sets `language=en` (override with `TRANSCRIPTION_LANGUAGE`) and temperature 0, and passes the last few turns as context so a segment that starts mid-sentence is heard in context. With whisper-1 the per-phrase confidence is used to drop stock phrases the recognizer invents over silence ("Thank you.", "Thanks for watching").
- **Segments end at pauses.** The browser ends a segment at the first pause after 6 seconds of audio, and at 22 seconds at the latest, instead of every 15 seconds. Sentences are cut in half far less often.
- **Speaker turns from content.** One microphone hears both people and the speaker button is often not pressed in time. After transcription, `Provider.split_turns` asks the HUIT model to divide the segment's words between the two participants using their roles and the question-and-answer structure. The selected speaker button is passed as a hint. The model may not change a word: output whose text differs from the transcription is discarded and the whole segment stays with the selected speaker. Turns labeled this way carry `speaker_source: "content"`, show an "auto" tag in the transcript, and can be corrected by hand. This is inference from wording, not voice recognition; set `SPEAKER_TURNS=manual` to turn it off. It costs one extra model call per segment.
- **One issue, one settlement.** Points linked by `contests` form one issue. When an agreement settles any of them, `close_settled` settles the rest and marks them addressed, so superseded proposals do not stay open.
- **Analysis tab.** One tab: headline counts, a convergence chart, an Island of Agreement panel (agreed, contested, waiting for an answer) and the balance comparison. The argument map, the backlog chart and the open-points-by-age table were removed.
- **Convergence chart.** Points linked by `contests` form an issue. When the points on both sides carry a number or a date (read from the point wording by `parseValues`), each side's offers are drawn as a stepped line over turns. Two measures are reported per issue: gap closed = 1 − |a_T − b_T| / |a_0 − b_0|, and each side's share of the movement = |x_T − x_0| / (|a_T − a_0| + |b_T − b_0|), where 0 is a side's first offer and T its latest (or the agreed value). Issues without readable figures are listed as plain sequences. A figure flagged needs_review is drawn hollow with a question mark and still counts in the measures.

## Proposal outcomes and final review (ledger-v8)

Existing `unaddressed`, `partially_addressed`, and `addressed` statuses track response
handling. They have never meant that both people agreed. New optional `outcome`
values distinguish `pending`, `accepted`, `rejected`, and `superseded`; old sessions
remain readable without the field. The interface displays the outcome when present.
A rejected proposal may be closed while the underlying issue remains unsettled.
Only separate current agreement records describe accepted terms. Closed-proposal
counts are not a measure of how many negotiation subjects reached agreement.

Points now carry a stable optional `issue_id` for one independently negotiable
subject. A supported agreement can retire older alternatives on that subject,
including alternatives raised by the same person without a direct `contests` link.
Separate conditions, points raised or revised after the agreement, and agreements
flagged for review do not trigger automatic closure. An expanded settlement link
still requires an actual later opposite-speaker response. This is structural
validation; whether the words support acceptance remains a model judgment.

Unknown-speaker turns are provided in chronological `context_utterances` while
known-speaker non-setup turns remain the only citable evidence. This preserves
context without guessing identity or using uncertain speech as proof of acceptance.
Voice introductions stay excluded from both lists. Response citations must follow
the original proposal and belong to the other participant. Invalid outputs still
get one bounded repair attempt; unsupported results remain retryable errors.

End recording schedules one complete-conversation review after browser uploads and
server processing drain. The recap waits for the review. Session tools also exposes
**Recheck complete conversation** for saved conversations. `POST /api/sessions/{id}/review`
returns 409 while saved audio is pending, respects manual overrides, preserves raw
model events, and caches successful reviews by last turn and prompt version.
Transcript corrections invalidate that cache. A review is an additional HUIT call
in live mode (plus at most one validation repair), not a transcription correction.
Garbled words or unknown identities may still need manual correction and review.

Automated resolution fixtures exercise rejection, replacement, conditional-issue
separation, later challenges, evidence order, unknown context, review gating,
idempotency and corrections. Faked-provider tests establish system mechanics,
not semantic model accuracy on live conversations.
