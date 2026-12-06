# Negotiation Memory Assistant

Local shared conversation record for CS 2822R. Tracks points, responses, and explicit agreements with transcript evidence.

## Experiments in the paper

The final report ("Common Ground") evaluates the ledger in four experiments. Commit links in the report (`e5aee85`, `dbd3154`) point to the frozen sources used for each run; both are in `main`'s history.

| Experiment | Code | Fixtures | Results |
| --- | --- | --- | --- |
| 1. Running ledger vs. direct analysis (CaSiNo) | `scripts/run_comparison.py`, `experiment1/gpt54mini-run/`, `experiment1/gpt54mini-continuation/` | five held-out CaSiNo dialogues (`experiment1/*/inputs/`) | `experiment1/scoring/` (two-model scores, match decisions), `experiment1/labels/` (original annotation exports) |
| 2. Recovery from a planted false agreement | `scripts/run_error_recovery.py`, `scripts/final_exp2.py` | `examples/experiment2/` | gpt-4o-mini: `results/exp2-final/`; gpt-5.4-mini: `gpt54mini-rerun/results/exp2-rep{1,2,3}/` |
| 3. Scripted behavior cases | `scripts/run_behavior_cases.py` | `examples/behavior_cases.json`, `examples/behavior_cases_long.json` | gpt-4o-mini: `results/exp3-rep{1,2,3}/`, `results/exp3-repeats-summary.json`; gpt-5.4-mini: `gpt54mini-rerun/results/exp3-{short,long}-rep{1,2,3}/` |
| 4. Class simulations and within-pair recall | the app itself | scenario sheets and answer keys are in the shared Experiment 4 materials document linked from the report | recall scores are reported in the paper; recordings are not published |

`docs/exp2-paper-brief.md` and `docs/exp3-paper-brief.md` summarize Experiments 2 and 3; `gpt54mini-rerun/README.md` describes how the reruns were launched. `results/README.md` explains each results folder; earlier Experiment 3 pilots are in `results/pilots/`.

## Run

Use Python 3.12+. Run `./launch.command`, then open http://127.0.0.1:8000. The first launch installs dependencies in `.venv`.

The default mode is **demo**: synthetic interpretation for interface checks, not actual LLM analysis or evaluation evidence. For HUIT, copy `.env.example` to `.env`, set `APP_MODE=live`, and supply your authorized key and model IDs locally. Never commit credentials. Live audio and transcript text are sent to HUIT; local hosting does not mean offline processing. Model access and transcription quality require a real account smoke test.

## Remote access

To open one laptop's running app from other laptops, run a Cloudflare quick tunnel and start the app with `ALLOWED_HOSTS=<tunnel hostname>`. See `docs/remote-access.md` for the steps and what to check before sharing the link. The link has no login, and it works only while the host laptop is running both processes.

## Development

Run `.venv/bin/python -m pytest`. See `docs/implementation.md` for scope, behavior, and validation, and `docs/evaluation.md` for accuracy evaluation.

Real recordings and transcripts belong in `sessions/`, which is excluded from Git. Synthetic fixtures alone belong in `examples/`.

## Temporary public pilot link

Install Cloudflare's CLI once with `brew install cloudflared` in your Mac Terminal.
Then run `./launch-tunnel.command` from this repository. It prints a temporary
HTTPS URL, configures that exact hostname for both Host and browser Origin checks,
and starts the app on port 8001. Keep the Mac awake and Terminal open; Control-C
stops both processes. A new launch produces a new hostname. The launcher requires
a free port 8001 and uses the existing local `.env` for HUIT configuration.

The tunnel serves only `sessions/tunnel-pilot/`, so existing sessions elsewhere
under `sessions/` are not listed or accessible through this instance. Previous
tunnel-pilot sessions DO remain accessible on subsequent launches. There is no
per-person login or session access control: anyone with the link can list, read,
change and export every pilot session, create sessions, and incur HUIT usage.
Use only for the intended shared pilot group. Each pair should create a separate
session and record from one device. This is not a private multi-user service.

Audio is buffered in the recording browser's IndexedDB in approximately one-second
chunks, then uploaded as mono WAV segments at a speech pause after 3 seconds,
after at most 8 seconds, at a manual speaker switch, or on stop. Uploaded files are saved on the hosting Mac under
`sessions/tunnel-pilot/<session-id>/audio/`. Transcripts, state and model/correction
logs are stored alongside them. Audio/text pass through Cloudflare and are sent
to HUIT; they are not processed exclusively on the Mac. The API key stays server-side.

Stop recording and wait for uploads to finish before downloading the combined
WAV and session ZIP. Confirm the latest transcript and analysis have completed;
use Retry for processing failures. WAV concatenation omits pauses and requires
matching audio formats; original segments remain in the ZIP if formats differ.
Pending browser audio recovery needs the SAME browser profile and URL. Changing
the tunnel hostname makes old-origin pending audio inaccessible from the new URL;
do not restart a tunnel until uploads have finished. Uploaded server files survive
app restarts. A crash can lose the final unflushed fraction of a second, and clearing
site data can remove unsent browser audio.

Run a real two-person microphone test through the public URL before sharing it.
Automated tests simulate HTTPS Host/Origin and persistence/export behavior; they
do not establish live tunnel connectivity, microphone quality, or LLM accuracy.

## Automatic speaker detection

New sessions use **Pyannote speaker detection + HUIT**. On the audio setup screen, click **Test person 1 audio**, then **Test person 2 audio**. Each participant reads a
personalized name-and-role line in turn; after both voices save, the three-column
conversation opens automatically without switching speaker buttons.
Those opening turns stay in the recording and transcript, labeled Voice setup,
but are excluded from points, agreements and analysis charts. The local option needs
optional Pyannote dependencies and model access.
Existing sessions retain their original manual-speaker behavior.

See [automatic speaker setup and deployment](docs/automatic-speakers.md) for exact
configuration, hosted deployment, simultaneous-group limits and validation status.
The automatic pipeline processes saved audio chunks rather than a persistent
streaming connection. Real speaker accuracy and classroom capacity need rehearsal.

## Import an existing transcript

Create a new conversation using the two names in your transcript, then open
**Session tools → Import a transcript**. Paste text or upload a UTF-8 `.txt` or
`.json` file (up to 1 MB / 1,000 turns). Preview checks the complete transcript
without model calls. **Import and analyze** saves all turns and the original
source before running the existing ledger analysis once on the full conversation.
Use Retry if analysis fails. Imports require an empty conversation and do not
replace an existing recording or transcript.

Text uses one `Name: text` turn per line; indent continuation lines. The exported
`[u1] Name (1.5s): text` format is also accepted. JSON accepts an array of
`{"speaker":"Name","text":"...","start_ms":0,"end_ms":1000}` objects or an
object with an `utterances` array (including exported `state.json`). Names must
match the session participants exactly. Timestamps are optional; untimed turns
keep zero timestamps, so duration-based measures are unavailable for those turns.
Only transcript turns are imported; agreements and point statuses are reanalyzed.
The `is_introduction` JSON flag and exported `[voice introduction]` text marker
preserve voice-setup exclusions when a saved transcript is imported again.
The original source is included in the session ZIP. Live analysis uses HUIT;
demo mode still produces placeholder interpretations.

## End-of-session summary

End recording opens one popup with agreements, open points grouped by participant,
and a link to Analysis. Copy summary copies the agreements and open points together.
The popup waits for pending uploads, transcription and ledger analysis. If processing
fails or browser audio still needs recovery, retry before copying a final summary.

The automatic audio mode assigns speakers from their opening voice introductions;
manual sessions can additionally infer speaker turns from the transcript content
(`SPEAKER_TURNS=auto`), using the selected name as a fallback. Content inference is
not voice recognition and still needs review. Use `SPEAKER_TURNS=manual` to rely
strictly on the selected name in manual sessions.

## Live audio processing

Automatic-speaker recordings now use a durable background audio queue. Audio is
sent at pauses after 3 seconds, or after at most 8 seconds; the page checks results
every second. Uploads acknowledge after the original audio and queue record are
saved, without waiting for recognition, transcription or ledger analysis.

Up to eight chunks can be prepared ahead. Full-chunk HUIT transcription runs in
parallel with cached Pyannote voice matching (at most three transcription calls
across this backend). Uncertain identities remain visible as Unknown speaker;
they do not block or trim the transcript. Local inference remains bounded. The preceding chunk's ledger analysis can run at the same time.
Results are applied by recording sequence; an unfinished or failed earlier chunk
blocks later transcript/ledger updates. Retries reuse saved recognition results
and cannot duplicate already applied turns. Interrupted jobs resume on server
startup. A full inbox retains further audio in the browser until uploads are retried.
The recap stays pending until all accepted audio is processed. Manual sessions keep
their existing endpoint and behavior. Run only one backend worker with persistent
`DATA_DIR`; this file queue is not a distributed worker queue.

`PYANNOTE_DEVICE=auto` uses CUDA when available, otherwise CPU. Set `cpu`, `cuda`,
or `mps` explicitly to select a device; MPS must be tested on the target Apple host.
Unavailable recognition devices leave successful transcripts labeled Unknown speaker.
The model preloads at server startup in configured live mode and remains loaded between chunks. Recognition, queue wait, transcription
and analysis timings are written to session-local `recognition_timings.jsonl` and
`audio_timings.jsonl`. Cached voice embeddings and parallel requests reduce waiting, but
real-time performance still depends on the hosting machine and HUIT latency.

## Updating the shared site and validating capacity

A Cloudflare quick-tunnel link forwards to the running host; pushing a branch does
not redeploy that host. See [live rollout and validation](docs/live-validation.md)
for the safe host updater, actual CPU measurements, two-person rehearsal and GPU
benchmark commands. `./update-live.command` must run on the hosting computer after
active sessions have finished and the old tunnel is stopped. It produces a new
public URL. The current CPU measurements do not establish classroom capacity.
