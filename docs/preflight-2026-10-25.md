# Pre-simulation rehearsal — October 25, 2026

## Scope and source

A live HUIT test of transcription, record updates, persistence, export, replay, browser capture and speaker switching. This is development testing, not a held-out evaluation or a classroom accuracy estimate.

Source: Chawla et al., CaSiNo, https://github.com/kushalchawla/CaSiNo (CC BY 4.0). Used dialogue index 0: 11 spoken turns, 232 reference tokens, approximately 68 seconds. Removed emoji and excluded nonspoken Submit-Deal/Accept-Deal events; no private priorities or outcome metadata were supplied to the model. Rendered dialogue text using macOS Samantha text-to-speech into mono 16 kHz WAV files. This uses one synthetic voice with manually supplied alternating participant labels; it does not test automatic speaker recognition.

## Observations

- Initial live audio upload: all 11 turns transcribed and saved. Word edit distance 7/232 = 3.02% after lowercasing and punctuation removal. Six differences were digit/word formatting; one was an omitted “we”. With those number variants normalized, the edit distance is 1/232 = 0.43%. Neither figure establishes performance on natural or noisy speech.
- Initial upload-to-analysis response time: median 6.76 seconds, maximum 9.01 seconds. This excludes time spent speaking/collecting a chunk and frontend polling; it is not total live display delay.
- Combined recording downloaded successfully and contained 68.052 seconds. ZIP export included all 11 WAVs, transcript, original model outputs, state snapshots and speaker events. Saved turns survived reload.
- Browser microphone test: played a synthetic request and acceptance aloud through the laptop. Both sentences were captured accurately and appeared under their selected participants. Speaker switch and stop flushed audio. Four segments were saved; one had no recognized speech. An unrelated sentence appeared in the interval between scripted turns. Its cause was not established (background audio versus transcription hallucination); microphone isolation still needs a human rehearsal.
- Evidence dialog linked the request and response, and session state survived page reload and backend restart.

## Bugs found and fixes

1. Empty transcription blocked later audio. Empty recognized text now marks the saved segment as no-speech and permits subsequent input/replay; the WAV is retained. Missing/malformed response fields still fail visibly.
2. Model outputs sometimes omitted required evidence. Instructions now explicitly require source and response IDs. One bounded repair attempt is allowed; rejected outputs are logged. If the repair still claims a point is addressed without response evidence, the applied point stays unaddressed and is explicitly flagged Needs review. Raw and applied outputs are both preserved; raw invalid output is not credited as valid. Other validation failures remain visible rather than fabricating references.
3. An old error remained on screen after success. Successful refreshed state clears the obsolete error. Reconnection also restores the status even when session data has not changed.
4. A replay incorrectly labeled a final “Is that a deal?” proposal as agreed. Instructions now require a proposal and subsequent acceptance of the same terms, and validation requires current agreement evidence from both participants. This structural rule cannot by itself prove semantic agreement; human evaluation remains necessary.

## Reproduction and retained artifacts

Local ignored artifacts are under `sessions/preflight-casino/`: `run.py`, per-turn generated WAV/AIFF, `combined.wav`, `export.zip`, and `report.json`. The report preserves the initial run and later replay outcomes rather than overwriting failed results. Dataset download used `/tmp/casino-preflight.json`. Test recordings and raw session logs are intentionally not committed.

The final acceptance probe adds a clearly synthetic acceptance after the original dialogue. It is a regression example, not an original CaSiNo utterance or evaluation label.

## Before the classroom trial

Run a two-person rehearsal on each intended laptop using the actual microphone. Check normal speech, a pause, a speaker switch, simultaneous/background speech, and the saved recording. Leave the browser active and select the correct microphone. Pause during breaks. Verify that both speakers are audible and distinguish “addressed” from “agreed.” Keep transcript corrections available and independently review agreement terms. This rehearsal does not replace human gold annotation for argument quality, nor does it establish long-session reliability or classroom-noise robustness.

## Final verification and readiness

The revised replay resumed its persisted queue and completed all 11 original audio turns without losing or duplicating turns. It ended idle with no current agreements, as expected when nonspoken dataset acceptance events are excluded. Adding the separately labeled synthetic acceptance produced the specified allocation, with evidence from both the original proposal (`u11`) and acceptance (`u12`). Earlier failed runs remain in the JSON report.

The model's argument mapping is NOT fully validated. Manual inspection of the final replay still found missed later proposals and an earlier statement used as a response to a later point (u2 cited for a point introduced at u3). Nonempty, existing evidence IDs do not establish correct interpretation or chronology. These are open reasoning-quality issues, not a measured argument-accuracy score. Treat the ledger as provisional, inspect evidence and correct it during the pilot; do not claim reliable autonomous negotiation understanding.

Automated checks after the changes: 26 Python tests plus 12 subtests, and 4 Node tests pass. Fixes include tests for blank audio/replay recovery, bounded model repair, conservative unsupported closure, two-party agreement evidence, stale error clearing, and reconnection status.

Readiness: recording/transcription/storage and the basic shared UI passed these limited checks. Suitable for a supervised rehearsal/pilot with corrections and saved audio, not a guarantee of classroom reliability. A real two-person microphone rehearsal and human annotation of argument outputs remain outstanding.
