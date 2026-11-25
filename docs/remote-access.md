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
