# Negotiation Memory Assistant

Local shared conversation record for CS 2822R. Tracks points, responses, and explicit agreements with transcript evidence.

## Experiments in the paper

The final report ("Common Ground") evaluates the ledger in four experiments. Commit links in the report (`e5aee85`, `dbd3154`) point to the frozen sources used for each run; both are in `main`'s history.

| Experiment | Code | Fixtures | Results |
| --- | --- | --- | --- |
| 1. Running ledger vs. direct analysis (CaSiNo) | `scripts/run_comparison.py`, `experiments/experiment1/gpt54mini-run/`, `experiments/experiment1/gpt54mini-continuation/` | five held-out CaSiNo dialogues (`experiments/experiment1/*/inputs/`) | `experiments/experiment1/scoring/` (two-model scores, match decisions), `experiments/experiment1/labels/` (original annotation exports) |
| 2. Recovery from a planted false agreement | `scripts/run_error_recovery.py`, `scripts/final_exp2.py` | `examples/experiment2/` | gpt-4o-mini: `experiments/results/exp2-final/`; gpt-5.4-mini: `experiments/gpt54mini-rerun/results/exp2-rep{1,2,3}/` |
| 3. Scripted behavior cases | `scripts/run_behavior_cases.py` | `examples/behavior_cases.json`, `examples/behavior_cases_long.json` | gpt-4o-mini: `experiments/results/exp3-rep{1,2,3}/`, `experiments/results/exp3-repeats-summary.json`; gpt-5.4-mini: `experiments/gpt54mini-rerun/results/exp3-{short,long}-rep{1,2,3}/` |
| 4. Class simulations and within-pair recall | the app itself | scenario sheets and answer keys are in the shared Experiment 4 materials document linked from the report | recall scores are reported in the paper; recordings are not published |

`docs/exp2-paper-brief.md` and `docs/exp3-paper-brief.md` summarize Experiments 2 and 3; `experiments/gpt54mini-rerun/README.md` describes how the reruns were launched. `experiments/results/README.md` explains each results folder; earlier Experiment 3 pilots are in `experiments/results/pilots/`.

## How it ran during the class

- **Hosting.** The class simulations and study sessions ran on one team laptop, which served as the shared screen; other devices could reach it through a Cloudflare quick tunnel (`docs/remote-access.md`). From November 24 an always-on, password-protected Fly.io copy was also available for instructors to try the app (`docs/hosted-demo.md`).
- **Speakers.** That laptop had the optional Pyannote dependencies installed, so speakers were matched by voice against each participant's setup recording, and speech left unidentified was labeled from the conversation content. The Fly.io copy does not install Pyannote, so it uses content inference only. See [Automatic speaker detection](#automatic-speaker-detection).

## Run

Use Python 3.12+. Run `./launch.command`, then open http://127.0.0.1:8000. The first launch installs dependencies in `.venv`.

The default mode is **demo**: synthetic interpretation for interface checks, not actual LLM analysis or evaluation evidence. For HUIT, copy `.env.example` to `.env`, set `APP_MODE=live`, and supply your authorized key and model IDs locally. Never commit credentials. Live audio and transcript text are sent to HUIT; local hosting does not mean offline processing. Model access and transcription quality require a real account smoke test.

## Hosting

The always-on hosted copy runs on Fly.io behind a shared password; `docs/hosted-demo.md` covers deployment (by hand with `fly deploy`; merging to `main` does not redeploy it) and its limits. To share one laptop's app instead, run a Cloudflare quick tunnel as described in `docs/remote-access.md`; that link has no login and works only while the laptop is running.

## Development

Run `.venv/bin/python -m pytest`. See `docs/implementation.md` for scope, behavior, and validation, and `docs/evaluation.md` for accuracy evaluation.

Real recordings and transcripts belong in `sessions/`, which is excluded from Git. Synthetic fixtures alone belong in `examples/`.

## Automatic speaker detection

New sessions transcribe with HUIT and identify speakers in two steps. If the optional Pyannote dependencies are installed (`pip install -r requirements-diarization.txt`, plus `HF_TOKEN` or a downloaded `PYANNOTE_MODEL_PATH`), each chunk is matched against the participants' setup recordings. Any speech still unidentified is then labeled from the content of the conversation and marked as inferred (`SPEAKER_FALLBACK=auto`, the default). Without Pyannote, all labels come from that content step, which is how the Fly.io copy runs. On the audio setup screen, click **Test person 1 audio**, then **Test person 2 audio**. Each participant reads a
personalized name-and-role line in turn; after both voices save, the three-column
conversation opens automatically without switching speaker buttons.
Those opening turns stay in the recording and transcript, labeled Voice setup,
but are excluded from points, agreements and analysis charts. Existing sessions retain their original manual-speaker behavior.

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

With Pyannote installed, the automatic audio mode assigns speakers from their opening voice introductions (otherwise from the conversation content);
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
parallel with cached Pyannote voice matching when Pyannote is installed (at most three transcription calls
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

