# Automatic speakers: Pyannote with contextual fallback + HUIT

HUIT can serve multiple groups through the same backend API key, subject to the
account's access, quota and rate limits. Hosting a website does not require a
separate speech provider. The missing function is automatic speaker labeling,
which is implemented separately from the HUIT negotiation ledger.

## Audio modes

| Setting | Speaker detection | English transcription | Negotiation analysis |
| --- | --- | --- | --- |
| `local_huit` | Pyannote, then contextual LLM inference for unknown spans | Existing HUIT audio endpoint | Existing HUIT responses endpoint |
| `manual` | Original speaker controls | Existing HUIT audio endpoint | Existing HUIT responses endpoint |

The browser shows the server's configured default (`AUDIO_PIPELINE`, default
`local_huit`). Each new session explicitly selects a pipeline and retains it.
Existing sessions and API clients omitting the new field retain manual behavior.
No failure switches providers or changes billing destinations. Unknown voice matches can
receive explicitly marked content-inferred speaker estimates, as described below.
The mode cannot be changed halfway through a recorded session; create a new one.

## Local HUIT setup

For voice recognition (optional when the LLM fallback is configured):

1. Install optional dependencies into the backend environment:
   `.venv/bin/python -m pip install -r requirements-diarization.txt`.
2. Open https://huggingface.co/pyannote/speaker-diarization-community-1 and accept
   its access conditions using your own Hugging Face account. Create a read token.
3. Add `HF_TOKEN=...` to the server's ignored `.env`. Keep `APP_MODE=live` and the
   existing HUIT credentials. Set `AUDIO_PIPELINE=local_huit`.
4. Restart the backend, create an automatic local session, and start with the guided introductions.

Alternatively, download the model beforehand and set `PYANNOTE_MODEL_PATH` to
its directory. No Hugging Face token is needed for a completely local model.
The model runs on the server, never in visitors' browsers. It has no per-minute
hosted diarization charge, but uses server compute. HUIT charges/quota still apply.
Dependency detection in `/api/config` is a preliminary setup check, not proof that
the model can load, that credentials have access, or that voices will be accurate.
The first inference can require model downloads and be much slower than later ones.

## Recording flow and identity

Enter two participant names and roles, then click **Test person 1 audio** on the
audio setup screen. Each person reads “My name is [name], and my role is [role]”
using their setup values, first participant then second. Click Finish once the script is read (at least
5 seconds). Each sample finishes automatically by about 9 seconds. After the first sample,
click **Test person 2 audio** when the second person is ready.
The other person stays quiet. Both voices must save before the three-column
conversation opens automatically. There is no introduction banner on the board.
Read the entire displayed line, including its neutral closing sentence. The
browser now requires at least 5 seconds per sample (and caps it at about 9),
giving the matcher more voiced speech than a brief name alone. The microphone
stays on between the voice check and conversation.
The opening turns stay in the original audio and transcript, with a Voice setup
label. They are excluded from the argument model, points, agreements and analysis
charts. Participant names and roles still come from the session setup fields. The voice-to-name mapping uses
the entered participant order, not an unverified inference from spoken names.
Automatic modes hide the recurring speaker buttons and disable their shortcuts.
Manual text entry has its own speaker dropdown; speaker corrections remain available.

Each original WAV is saved. The live provider transcribes the entire chunk with HUIT
while Pyannote voice embeddings match short windows against the two enrolled samples.
Reference embeddings are cached by session and sample content; the full diarization
and clustering pipeline no longer reprocesses both introductions for every live chunk.
The existing cropped adapter is retained only for custom providers without timed ASR.

ASR words or phrases are labeled using overlapping voice windows. Coarse phrase
timestamps can be inaccurate; when identity is unclear, the transcript says
**Unknown speaker** and retains the text. Correct that label in Details to include
it in participant-specific points and analysis. Before leaving a span unknown, the
backend can try the contextual LLM fallback below. Remaining unknown speech is excluded from
participant-specific ledger evidence until corrected. Similar enrollment samples
(such as one person rehearsing both slots) keep transcription running with unknown
identity. A recognition model failure also preserves successful ASR output.
The full recording download includes every server-acknowledged chunk, even if its
recognition failed or processing is pending. Audio still waiting in the browser
must finish uploading before the server can include it.

Opening segments and their participant
indices are retained in browser IndexedDB until both references have been saved
and the original segments have been uploaded. A page reload needs the same browser
and origin to recover unsent introductions. This is an identity-anchoring heuristic, not a voice
recognition guarantee. It assumes exactly two participants; overlapping speech,
background voices and similar voices can still be misassigned. Verify with real
speech and retain corrections. To replace introductions after any conversation audio has reached the server,
create a new session.
Changing microphones/sample rates also requires new references in a new session.

## Speaker fallback order

1. Pyannote matches speech against the enrolled voices. Confident matches stay unchanged.
2. With `SPEAKER_FALLBACK=auto` (default), any unknown spans in a non-setup chunk get
   at most one contextual HUIT model call, bounded to 20 seconds. It sees the two names,
   session context, the preceding eight non-setup turns, and current voice-labeled/unknown
   spans. In live capture this happens when the chunk is applied in recording order, after
   earlier transcript updates, rather than during speculative recognition of later chunks.
3. The LLM may divide unknown text between the two participants or abstain with null.
   Output is checked for exact word/punctuation order and complete coverage. It cannot
   change confident voice labels, invent a third person, edit words, or omit speech.
   Invalid output, timeout or provider failure leaves the original unknown spans intact.
4. Remaining unknown labels can be corrected in transcript Details. There is no automatic
   guess from a selected-speaker button in this mode. Manual-speaker sessions retain their
   separate controls/content-split behavior.

Content-inferred turns show **inferred** in the transcript and retain
`speaker_source=content_fallback`. Splitting a coarse span estimates its sub-turn times
from text length; these carry `timing_source=estimated_from_text`, not measured word timing.
Inference decisions, raw output, context and failures are logged in `speaker_events.jsonl`
with `speaker-fallback-v2`. Requests supply explicit zero-based indices and a list
of the only unknown indices the model may return. Applied labels are saved before transcript append and reused
on retry. A fresh audio replay recomputes them in a separate session. Voice introductions
never use this fallback or enter the argument model.

When Pyannote dependencies or model-access configuration are missing, automatic mode can
still proceed through transcription plus LLM inference if HUIT transcription and ledger-model
settings are configured. It still requires both setup samples to be saved. Set
`SPEAKER_FALLBACK=off` for strict voice-only labels; missing Pyannote setup then remains a
blocking error. Inference adds one HUIT call for an uncertain chunk, not for every turn.
The fallback uses the same HUIT service: it cannot restore missing transcript words or
provide an independent transcription service when HUIT is unavailable. Saved audio remains
retryable. Content inference can be wrong, so labels remain inspectable/correctable estimates.
Automated regression tests establish these mechanics; real two-person audio/LLM accuracy
must be checked separately before claiming an improvement.

## Deployment and simultaneous groups

Both modes work on a backend serving a deployed website. Keep keys on that server
and use HTTPS for browser microphone access. Each session has its own references,
audio and transcript; per-session processing is serialized. Local model inference
runs outside the event loop and one job at a time across groups, so other requests
remain responsive but several groups can create a backlog. HUIT network calls may
run concurrently across sessions. This does not establish a tested capacity or
account-specific HUIT concurrency allowance.

The existing file store and in-process locks require **one backend worker** and a
persistent disk for `DATA_DIR`. Multiple replicas/workers require shared durable
storage, distributed locks and a processing queue; do not scale this version just
by adding Uvicorn workers. Cloud hosting also needs the optional model dependencies
and sufficient CPU/memory for the local pipeline. There is currently no per-group
login/access control: separate processing state is not an access-control boundary.

Before classroom use, measure end-to-end delay and processing backlog with the
expected number of groups, check HUIT quota, and rehearse microphones, introductions,
voice swaps, silence, reconnect/retry, export and restart. Automatic mocks verify
routing and persistence, not transcription accuracy, voice accuracy or throughput.

## Validation status

The Pyannote adapter and app integration have automated coverage with simulated
model outputs. Actual Pyannote inference and HUIT live calls need separate smoke
tests; see the test commands below. No paid
provider credentials are included or required for unit tests.

Primary references:
- https://huggingface.co/pyannote/speaker-diarization-community-1
- https://portal.apis.huit.harvard.edu/docs/ais-openai-direct/1/routes/audio/transcriptions/post

## Tests

Run the dependency-free integration suite and browser audio/control checks:

```sh
.venv/bin/python -m pytest -q
node --test tests/frontend_audio.test.cjs
```

These tests cover reference exclusion, speaker-label swaps between requests,
silence, invalid references, sample-rate changes, retries, persistence, audio replay,
simultaneous groups, bounded model concurrency, model invocation/caching, and
one continuous recording with opening introductions. They use mocked inference;
they do not measure actual speaker recognition.

After installing `requirements-diarization.txt` and configuring `HF_TOKEN` or
`PYANNOTE_MODEL_PATH`, run the real model test. On macOS, first generate a clearly
labeled synthetic fixture using two system voices:

```sh
.venv/bin/python scripts/prepare_speaker_fixture.py
PYANNOTE_RUN_MODEL_TESTS=1 PYANNOTE_TEST_AUDIO_DIR=sessions/pyannote-smoke \
  .venv/bin/python -m pytest tests/test_pyannote_model.py -q -s
```

The generator uses Samantha and Daniel by default; `--voice-a` and `--voice-b`
select other installed voices. It refuses to overwrite an existing fixture; use
`--output sessions/pyannote-smoke-2` for another run and update the test directory.
On other systems, supply a fixture directory with `voices/0.wav`, `voices/1.wav`,
`conversation.wav`, and a `fixture.json` containing `turns` with `speaker` (0 or 1),
`start`/`end` (seconds), and optional `text`. Use mono, 16-bit PCM WAV files at the
same sample rate. Include the original introductions in the conversation WAV.

The opt-in test uses real model inference, prints per-turn correctly assigned
voiced-frame fractions and elapsed time including model loading, and requires
at least 75% correct frames on every labeled turn. This is a smoke check on the
supplied fixture, not standard diarization error rate or a claim about classroom
accuracy. It does not call HUIT or assess transcription quality. Real human speech,
noise, similar voices and overlapping speech need separate labeled recordings.
The test is skipped in the default suite; explicitly enabling it makes missing
packages, model access or fixture files fail instead of silently skipping.

Current development results: the model is downloaded and loads successfully with
an authorized personal account. Actual Pyannote inference passed on an 18.1-second
assembled fixture of four clean, non-overlapping turns from the project's public
tutorial audio and RTTM speaker annotations. Correctly labeled voiced-frame
fractions were 1.0 for each of four turns. The measured run took 46.93 seconds
including model loading; this is a routing smoke test, not a real-time capacity
or classroom accuracy claim. Files/results are retained under ignored
`sessions/pyannote-public-icmzqi_t/`. Mac system speech synthesis produced empty
files in this environment, so labeled public speech was used instead.

## One-command setup on the Mac

Run `scripts/setup-speakers.command` from the repository in your normal Terminal (or
double-click it in Finder). It installs dependencies, verifies/downloads the model
using the explicit token in the ignored `.env`, runs unit/integration
tests, generates synthetic speech (or falls back to labeled public tutorial speech if
system synthesis is unavailable), and runs actual speaker detection without HUIT calls. It stops on any failure and saves smoke-test fixtures/results in ignored
`sessions/speaker-check.*` directories. It does not start or restart the app.
If the model requires account approval, accept its conditions on Hugging Face and
rerun the launcher. A passing synthetic test still needs a real two-person rehearsal.

The configured personal token now authenticates as `gardenial` and model access
is confirmed. Credentials remain in ignored `.env`; the installer does not fall
back to an unrelated cached account login.

To explicitly use the public annotated speech fixture instead of system synthesis:

```sh
.venv/bin/python scripts/prepare_public_speaker_fixture.py --output sessions/public-speaker-check
PYANNOTE_RUN_MODEL_TESTS=1 PYANNOTE_TEST_AUDIO_DIR=sessions/public-speaker-check/fixture \
  .venv/bin/python -m pytest tests/test_pyannote_model.py -q -s
```

The builder selects clean, non-overlapping turns from the Pyannote tutorial's
`sample.wav` and `sample.rttm`, records source URLs and SHA-256 hashes, and preserves
original speaker annotations. It is an assembled routing check and does not test
noise, overlapping speech, spontaneous name/role introductions, or unseen classroom
recordings. See the fixture manifest for exact provenance and selected intervals.

## Live validation completed

The personal Hugging Face token successfully downloaded and loaded the full model.
Actual model smoke tests passed on four clean assembled public-speech turns: all
scored voiced frames were assigned to the expected source speaker in this fixture.
The complete Pyannote-to-HUIT transcription adapter also succeeded and returned four
English turns with the expected speaker order. The retained public-speech result is
`sessions/pyannote-public-icmzqi_t/huit-pipeline-result.json`; model test reports are
in that same ignored directory.

Timing in this CPU-only runtime: the initial model smoke inference took 46.93s
including model loading, the full Pyannote + HUIT transcription run took 89.15s,
and a subsequent warm diarization call took 52.06s. Input conversation duration was
18.1s plus 8.3s of reference prefixes. A single-thread experiment also passed the
speaker check but was slower; no single-thread setting was adopted. GPU acceleration
was not available to this runtime. These runs were diagnostic, not a controlled
load benchmark, and show that this environment is too slow for several live groups
without further performance work or a faster inference server. No classroom capacity
claim follows from passing the smoke test.

The ordinary suite passes separately from opt-in model tests. A writable Matplotlib
cache is configured in ignored `.env` to avoid repeated slow system font discovery
when the audio dependencies first import. Hugging Face model/cache paths are also
local ignored configuration and must be set appropriately on a deployed server.

## Background live queue

The browser's automatic mode posts to `POST /api/sessions/{sid}/audio/queue`.
The response is HTTP 202 after audio and a sequence record are on disk, not after
analysis. `GET /api/sessions/{sid}` includes `live_audio.pending` and the last
accepted audio end time. This prevents a resumed recorder from reusing timestamps
while accepted chunks are still processing. Uploads are idempotent by segment ID
and must be contiguous in recording time; a gap, overlap or conflicting retry is
rejected before it can change the ledger.

Recognition/transcription uses bounded lookahead, while one session ledger lock
applies results in sequence. A later chunk may finish recognition first but stays
cached until every earlier chunk has been applied and analyzed. A failure blocks
that sequence until Retry. Original audio, cached recognition and per-turn recovery
keys survive restarts; startup resumes interrupted jobs. One backend process and
persistent storage are required. The legacy synchronous audio endpoint remains
available to old sessions, but cannot be mixed with the queue in the same recording.

CPU inference remains a possible bottleneck. `PYANNOTE_DEVICE=auto` selects CUDA
if available, otherwise CPU. Explicit `mps` is available for testing on supported
Mac hosts. No classroom throughput or latency claim follows from mocked tests.
Use the session timing logs and the actual-model smoke test to measure your host.

### CPU measurement, November 15, 2026

The actual-model smoke test passed on the existing assembled public two-voice
fixture: all four annotated turns had 100% correctly assigned energetic frames.
Recognition took 41.58 seconds including model loading for 18.1 seconds of
conversation plus the reference prefix. The runtime reported neither CUDA nor
MPS available. This confirms voice routing on that fixture, and also shows this
CPU configuration is not fast enough for live speech. It is not a before/after
speed benchmark or a classroom accuracy estimate. A supported GPU or faster
recognition host is required before claiming reliable real-time throughput.

## Introduction evidence boundary

The browser marks its two opening audio chunks with `intro_index` 0 and 1. The
backend persists that marker and tags their transcript turns `is_introduction`.
Only the first two automatic audio chunks can receive this marker. A duplicate
upload cannot change its purpose, and later conversation chunks cannot be hidden
as introductions. No phrase matching or model guess determines this boundary.

Before ledger analysis and validation, setup turns are removed from the model's
utterance list. Introduction-only input completes without a ledger call. The full
transcript and original WAV remain available, and processed-through accounting
still includes setup so the ending recap does not wait forever. Retry and both
replay modes preserve the exclusion. JSON exports retain `is_introduction`; text
exports use `Name (0.0s) [voice introduction]: ...`, which transcript import also
understands. Older recordings without an explicit marker are not reclassified by
guessing which speech was an introduction; start a fresh automatic session for
this behavior.

### Backpressure

At four pending chunks, capture uses 8–15 second chunks instead of 3–8 seconds
to amortize repeated speaker-reference inference. The 32-job server limit remains.
A full inbox returns HTTP 429; the browser retains the original audio and retries
in order with a 1–15 second backoff. Older backends returning the same queue-full
message with HTTP 409 are supported too. This reduces request overhead and manual
recovery, but does not guarantee real-time CPU inference.

### Full-chunk transcription validation

The real HUIT/Pyannote reproduction is:

```sh
.venv/bin/python scripts/check_live_transcription.py \
  --fixture sessions/public-speaker-repro-check/fixture \
  --output sessions/new-live-transcription-check
```

Prepare the documented public fixture first if it is absent. This command uses
HUIT API quota, an isolated session store, and prerecorded public voices. It tests
normal voice enrollment and one voice enrolled twice. It writes the normal-run
transcript, timing and voiced-frame label coverage to `report.json`. Label coverage
is not a word-error-rate measurement: silence and coarse ASR timestamps affect it.
The older `benchmark_live_audio.py` uses an untimed stub and exercises the legacy
diarization adapter, so its timings do not represent the new live implementation.

In a local CPU replay, processing 28.58 seconds of audio improved from about 142
seconds to about 24–25 seconds, excluding roughly 7 seconds of model startup.
The previously absent phrases were recovered; some speaker labels remain uncertain.
This is a small assembled-speech smoke test, not classroom-load or microphone proof.
