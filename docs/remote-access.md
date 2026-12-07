# Remote access through a Cloudflare quick tunnel

For the always-on, password-protected copy the professors use, see `docs/hosted-demo.md`.

## What this is

On October 25, 2026, Georgia opened the app to other laptops by running a Cloudflare quick tunnel in front of her local server (commit `e1af68e` added `ALLOWED_HOSTS` for this). This is not a hosted deployment. The server, session files, and HUIT key stay on the laptop that runs it; the tunnel only forwards an HTTPS `*.trycloudflare.com` address to `127.0.0.1:8000`. When that laptop sleeps or either process stops, the address stops working. Each tunnel run gets a new random hostname, so there is no permanent URL to bookmark.

As of November 1, 2026, no tunnel is running. The October 25 address no longer works.

## Start it

Requires `cloudflared` (`brew install cloudflared` on macOS). No Cloudflare account or login is needed for a quick tunnel.

1. In one terminal, start the tunnel and copy the hostname it prints (for example `some-random-words.trycloudflare.com`):

   ```sh
   cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8000
   ```

2. In a second terminal, start the app with that hostname allowed:

   ```sh
   ALLOWED_HOSTS=some-random-words.trycloudflare.com ./launch.command
   ```

   Use the bare hostname: no `https://` and no trailing slash. With a scheme included, every request is rejected (`400` for pages, `403` for saving). Multiple hostnames are comma-separated. The server still binds to 127.0.0.1; without `ALLOWED_HOSTS` it accepts only local requests, as before.

3. Open `https://<hostname>` and share it only with the team. Stop both processes (Ctrl-C) when finished.

A new tunnel means a new hostname, so restart the app with the updated `ALLOWED_HOSTS` each time.

## Before sharing the link

- **No login.** Anyone with the URL can list and open every session, play recordings, add turns, run replays, and download exports. The random hostname is the only protection. Do not post it publicly, and stop the tunnel after use.
- **The host's HUIT key and quota.** In live mode, all audio and text sent through the link goes to HUIT under the key in the host laptop's `.env`.
- **Data stays on the host.** Sessions are written to the host laptop's `sessions/` folder, not to anyone else's machine. Use Export to give someone else a copy.
- **Browser audio recovery is per address.** Unsent audio chunks live in browser storage for the exact address in use (see `docs/implementation.md`). Audio left from a recording at an old tunnel hostname, or at `127.0.0.1`, cannot be recovered from a new hostname. Let uploads finish ("Saved audio uploaded") before closing a tab or restarting the tunnel.
- **Microphone access works** because the tunnel address is HTTPS. A plain-HTTP network address would not allow microphone capture.
- Cloudflare intends quick tunnels for testing, with no uptime guarantee. A two-browser recording session over the tunnel has not been rehearsed; run the readiness checks in `docs/implementation.md` through the tunnel before relying on it in class.

## One-command launcher (`scripts/launch-tunnel.command`)

Install Cloudflare's CLI once with `brew install cloudflared` in your Mac Terminal.
Then run `scripts/launch-tunnel.command` from this repository. It prints a temporary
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

## Updating a tunnel host

A Cloudflare quick-tunnel link forwards to the running host; pushing a branch does
not redeploy that host. See [live rollout and validation](live-validation.md)
for the safe host updater, actual CPU measurements, two-person rehearsal and GPU
benchmark commands. `scripts/update-live.command` must run on the hosting computer after
active sessions have finished and the old tunnel is stopped. It produces a new
public URL. The current CPU measurements do not establish classroom capacity.
