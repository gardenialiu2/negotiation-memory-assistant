# Live rollout and validation

## Verified on November 15, 2026

The shared Cloudflare URL still serves the older backend: its `/api/config`
response has no `audio_pipelines` or `default_audio_pipeline` fields. A push to
GitHub does not update the computer hosting a quick tunnel. The public website
provides no host-management interface, and this workspace has no connection to
that host's operating system.

| Check | Observed result | What it establishes |
| --- | --- | --- |
| Simulated classroom queue | 10 groups, 5 chunks each, repeated uploads; all completed with correct order, ledger progression, isolation and no duplicates | Queue correctness under concurrent requests; providers are stubs |
| Real CPU recognition with 2 simultaneous groups | 18.1 seconds per group, capture-paced 8-second chunks; both completed, no errors or duplicate IDs | Actual recognition and ordered application across sessions |
| Speaker assignment | Per-annotated-turn correct energetic-frame fractions: 97.48%, 100%, 100%, 100%, in each group | Routing on clean assembled public speech, not classroom accuracy |
| CPU timing | 5.70-second preload; 68.28-second observed drain from capture start | This host cannot keep up with two live groups; includes up to 10 seconds of progress-poll overhead |
| Local upload acknowledgement | Median 30 ms; 95th percentile 57 ms | In-process ASGI transport only, not Cloudflare/network latency |
| GPU availability | CUDA unavailable; PyTorch built with MPS but MPS unavailable in this runtime | GPU performance cannot be measured here |
| Direct HUIT connectivity | Live-mode public-speech smoke attempt failed with `ConnectError` | Full HUIT throughput/latency cannot be measured from this runtime |
| Live microphones through the public URL | Not performed | Needs the updated host and two people speaking into a microphone |

The actual-model two-group benchmark used stub transcription and ledger providers:
no HUIT requests or charges came from that benchmark. The separate HUIT smoke
attempt used 3.3 seconds of public tutorial speech and failed to connect. No live
microphone or private conversation was captured. Detailed measured results are in
[validation/live-load-2026-11-15.json](validation/live-load-2026-11-15.json).

## Update on the hosting computer

1. Let active sessions finish and download their recordings/exports.
2. Stop the old app/tunnel Terminal with Control-C. This normally invalidates the
   old quick-tunnel URL; expect to share a new one.
3. In Terminal, enter the existing repository directory and run:

   ```sh
   git fetch origin
   git switch feat/automatic-speakers-transcript-import
   ./update-live.command
   ```

The updater checks for local changes and a running app before making changes,
fast-forwards this branch, installs/checks speaker dependencies, runs automated
and actual-model setup tests, and launches a new tunnel. It never overwrites
uncommitted work. If the local branch has diverged, it stops for review. Keep
local `.env` credentials on that host. Model access requires accepting Pyannote's
conditions and a Hugging Face read token, as described in
[automatic-speakers.md](automatic-speakers.md). Updating source alone does not
install that model or provide GPU capacity.

The first `git switch` can create a tracking branch from origin automatically.
If it reports conflicting local changes, stop and preserve those changes; do not
use a forced checkout or reset. A ZIP download without Git history needs an
initial Git checkout rather than this Git updater.

After launch, the new site's setup page should offer the automatic-speaker mode,
and `/api/config` should include `audio_pipelines`. A fresh session is required;
old manual sessions retain manual behavior.

## Two-person microphone rehearsal

This step requires people present; a prerecorded upload is not a live microphone
check. Open the updated HTTPS link on one device, create a fresh automatic session
with Alex (Buyer) and Jordan (Seller), and follow the guided introductions. Each
person should speak their own name and role alone for the whole opening turn.
Their audio is sent to the hosting computer and HUIT, as in ordinary live use.

Then speak this short synthetic negotiation, alternating real voices:

- Alex: “I need 300 units delivered Friday. My budget is $500.”
- Jordan: “I can offer 300 units for $550, delivered Monday.”
- Alex: “I can pay $500 if you deliver Friday.”
- Jordan: “I can supply the 300 units for $500 and deliver Friday.”
- Alex: “Yes, I agree to 300 units for $500, delivered Friday.”

Do not press speaker buttons. Check labels in the transcript, the original audio,
chronological turns, the proposed versus accepted delivery dates and amounts,
and that the final summary includes only the accepted terms. Include a pause,
a resumed recording, and a brief interruption to check recovery. End recording,
wait for all processing, copy the combined summary and export the session.
Inspect actual timings before inviting a class. Do not interpret the CPU/stub
benchmarks as a capacity commitment for this rehearsal.

## Repeat the real recognition benchmark on a GPU host

Use a persistent single-worker backend with the same model and dependencies. The
benchmark never calls HUIT and requires a previously downloaded model/cache.
Prepare the public fixture if necessary:

```sh
.venv/bin/python scripts/prepare_public_speaker_fixture.py --output sessions/public-gpu-fixture
```

Then run on a CUDA host:

```sh
.venv/bin/python scripts/benchmark_live_audio.py \
  --fixture sessions/public-gpu-fixture/fixture \
  --output sessions/gpu-load-check --groups 2 --chunk-seconds 8 \
  --device cuda --realtime
```

On a compatible Mac, try `--device mps` instead, using a fresh output directory.
The script rejects an unavailable device. It does not provision a GPU, enable
billing or claim that Apple acceleration is supported by every model operation.
Check voice accuracy as well as speed. A real classroom capacity test must then
include HUIT transcription and ledger latency, network conditions and realistic
recordings on the actual deployment host.
