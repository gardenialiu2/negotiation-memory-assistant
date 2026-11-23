# Audio recognition and complete exports

The original short transcript did not mean that the recording ended. The saved
archive contained the complete recording, but an 81 ms speaker-switch fragment
received HUIT's `audio_too_short` error (minimum 100 ms), leaving later audio
waiting for transcription. Original audio remains unchanged; only the upload
copy of a sub-100 ms WAV is padded with silence to 200 ms.

A separate long-audio test found recognized speech being removed locally when
`no_speech_prob` was high despite a confident `avg_logprob`. The filter now requires
both high no-speech probability and low transcription confidence to remove an
ordinary phrase. Existing low-confidence stock-phrase filtering remains. Literal
zero PCM bypasses recognition instead of producing invented words over silence;
quiet nonzero audio is still processed. Truncated WAVs are rejected and flagged.

Each participant should read the whole enrollment script alone for at least
5 seconds. Short introductions with little actual speech gave substantially
more unassigned voice matches in the recorded-audio checks. Neither voice
thresholds nor known-speaker anchors were loosened to improve the test score.
When identity is uncertain, the text stays visible as **Unknown speaker** or as
an explicitly marked **inferred** estimate. Details can correct a speaker; manual
speaker selection remains available when starting a new session.

**Redo voice setup** is the default recovery action on the test screen and in
Tools. It stops and flushes a test, saves its remaining audio in that browser,
and opens a fresh automatic session with the same participants. During a
conversation, pause first. Previous sessions and audio are retained separately;
redo does not replace their voice references or merge their transcripts.
**Tools → Use manual speakers** is a later fallback that starts a fresh manual
session. It never switches automatically or assumes an uncertain voice is the
other participant. Manual mode uses the name buttons or keys 1/2 as speaker hints.

The running host saves server data under its configured `DATA_DIR` (normally
`sessions/`). Browser IndexedDB retains audio waiting for upload. All clients of
one running host share that host's store; separate installations have separate
stores. Moving to another computer requires exporting/copying the session data.

The contextual fallback receives explicit source indices and may modify only
unknown spans. A rejected response, timeout or service outage preserves the
transcribed words and confident acoustic labels. Exported Unknown speaker turns
can now be imported again without inventing a participant or making that speech
citable as either participant's agreement evidence.

The second classroom recording exposed repeated unsupported agreement output
that blocked otherwise saved transcription after the model repair. The bounded
recovery now withholds a new agreement lacking evidence from both enrolled
participants, reopens linked points for review, and preserves the rejected output
in the model log. An invalid revision retains the existing agreement for review.
Unknown speaker cannot stand in for either participant's acceptance. Unknown
citations, malformed records and dropped history still fail strict validation.

The durable inbox prepares at most 8 chunks ahead. Real transcription calls stay
bounded to 3 across the backend and local inference stays serialized. When a
later transcription is already ready, the app applies that ordered prefix before
another full-ledger request. This avoids redundant analysis during catch-up while
preserving every audio segment and turn. The last ready prefix is analyzed; an
unfinished earlier recognition still prevents out-of-order application.

**Download** checks for audio still in browser storage and unfinished processing.
It asks the recorder to finish/recover/retry first. **Tools → Download saved
backup** can preserve the files already on the server when processing is broken.
Every ZIP includes `EXPORT-STATUS.txt` and `export-manifest.json`: recording
duration, original/derived WAV counts, checksums and unfinished/missing/invalid
files are explicit. Explicitly recorded transcription crops remain in the ZIP
without being counted twice as recorded duration. Untracked WAVs are flagged,
rather than being guessed to be crops from their filenames. The binary download endpoints use fixed-size
blocks, avoiding extremely slow line-by-line streaming of WAV/ZIP bytes.

Disk-full uploads return a recoverable storage error. Partial temporary writes
cannot take ownership of a recording ID, and the browser retains and retries the
same audio. A storage failure during metadata saving retains the saved audio too.
The setup warns when the host has less than 1 GB free. This host actually hit that
condition during testing; free storage before a long simulation. Browser retention
is a recovery mechanism, not extra disk capacity.

## Reproducing the checks

Run the regular backend and frontend checks:

```sh
.venv/bin/python -m pytest -q
node --test tests/*.test.cjs
```

The accelerated 30/60-minute test uses actual PCM bytes and production queue,
restart, failure/retry, recording and ZIP routes, with stub recognition/ledger
providers. It checks every combined audio sample and every original ZIP file:

```sh
.venv/bin/python scripts/check_long_exports.py \
  --output sessions/long-export-check --minutes 30 60
```

The frontend suite also feeds 60 minutes plus a final 81 ms through the real
recorder worklet at 48 kHz and checks every emitted sample. These accelerated
checks do not establish microphone quality, voice accuracy or real-time capacity.

For actual voice recognition, provide an authorized private fixture directory
containing `voices/0.wav`, `voices/1.wav`, `conversation.wav`, and `fixture.json`.
Use the fixture layout documented in `automatic-speakers.md`; optional
`participants` and `context` fields preserve role context. Source/expected
speaker labels must be documented honestly. This command uses real Pyannote,
real HUIT transcription and real contextual fallback, so it uses HUIT quota:

```sh
.venv/bin/python scripts/check_recorded_speakers.py \
  --fixture sessions/authorized-fixture --output sessions/recorded-voice-check \
  --repeats 3 --fallback auto --ledger live
```

Use `--ledger stub` to isolate real audio/voice processing from negotiation
analysis; reports label that distinction. The `swapped`, `same_voice`,
`recognition_failure`, and `fallback_failure` scenarios check enrollment order,
identical references and deliberately interrupted services. `--resume --repeats 1`
resumes exactly one saved test after an interruption, retrying identical audio
by ID. Detailed reports and recordings belong under ignored `sessions/`; exports
under `output/` are also ignored. Do not commit private audio or transcripts.

Aggregate measured results are in `validation/audio-reliability.json`. Actual
recorded voices were tested separately from synthetic storage/length tests.
Only selected interior spans have expected identity labels, drawn from the
original named recording rather than independent word-level human annotation.
These checks do not establish accuracy for overlapping/background voices, other
rooms, live microphones or a classroom's concurrent groups. A two-person room
microphone rehearsal is still needed before the simulation.
