# Hosted demo for the professors

An always-on, password-protected copy of Common Ground on Fly.io, set up on November 24, 2026 so the professors can try the app on their own time. It replaces the Cloudflare quick tunnel (`docs/remote-access.md`) for this purpose: it does not depend on anyone's laptop, and the address does not change.

- **URL:** https://common-ground-demo.fly.dev
- **Login:** a single shared password. Georgia set it as a Fly secret and shares it with the professors directly. It is not in this repo. The browser stays signed in for 30 days.
- **Owner:** Georgia's personal Fly.io account (app `common-ground-demo`, region `iad`). It is planned to run for about one month.
- **Deployed commit:** the `feat/hosted-demo` branch, deployed by hand with `fly deploy`. Fly has no GitHub connection, so merging to `main` does **not** change the hosted copy. The image label shows the deployed commit (`fly releases --app common-ground-demo --image`).

## What to try

1. Open the URL and enter the password.
2. **Finished examples (no recording needed).** Two CaSiNo negotiations (Chawla et al., [CaSiNo](https://github.com/kushalchawla/CaSiNo), CC BY 4.0) were imported as text, analyzed, and given a final review:
   - Dialogue 0: https://common-ground-demo.fly.dev/?session=05eeb729c5be4faa97691f281aaf2ca9
   - Dialogue 1: https://common-ground-demo.fly.dev/?session=1a31575567944d21870604623195acf9

   Each opens on the board. Look at the points, agreements and evidence links, then open the recap and Analysis. CaSiNo's nonspoken "Submit-Deal" and "Accept-Deal" buttons are written out as the last two turns (for example "I'm submitting this deal: …"), and each session's context says so. Participants' private priorities were not given to the model.
3. **Your own conversation.** Go to the start page (the logo), enter two names, keep "Automatic" speaker detection, and start. Allow the microphone, do the short speaker test, then hold a two-person negotiation for a minute or two. The board updates as the conversation goes. When you finish, open the recap and Analysis.
4. **Typed or pasted text.** Inside a session you can also type turns, or import a transcript (`Name: text` lines) into a new, empty session.

The app has no list of past sessions. A browser reopens the last session it used, and while a session is open the address bar shows its `?session=<id>` link, which you can bookmark or share with someone who has the password.

## Known limits

- **Speakers are identified from what is said, not from voices.** The hosted copy does not install pyannote or torch, so the `local_huit` pipeline transcribes with HUIT and then infers who said what from the conversation (`app/speaker_fallback.py`). Labels can be wrong, especially on short or ambiguous turns, and stay correctable in the transcript. Introducing yourselves by name at the start helps.
- **HUIT usage.** All audio and text goes to Harvard's HUIT gateway under the team's key, and counts against its quota and rate limits. Long recordings use more of it. If HUIT is unavailable or the quota runs out, transcription and analysis fail. Saved audio stays retryable.
- **Data is stored on the host.** Sessions, audio recordings and model logs are saved on the Fly volume (`/data`) in Georgia's Fly account. They survive restarts and redeploys, and are deleted when the volume or app is destroyed. Anyone with the password can see every session, so don't record anything private. Use Export in a session to keep a copy.
- **One shared password, no per-person accounts.** Everyone signed in sees the same sessions.
- **One small machine.** One worker on a shared CPU with 1 GB of memory. That's fine for one or two groups at a time. It is not a tested classroom capacity.
- **Storage warning.** The volume is 1 GB, and the app warns when free space is under 1 GB, so a "low on storage" banner shows on the start page. Recordings still save. Extending the volume (`fly volumes extend <id> --size 3`, about $0.30/mo more) removes the banner. Volumes can grow but not shrink.

## Cost

About $6 a month: one always-on `shared-cpu-1x` machine with 1 GB (about $5.70), a 1 GB volume ($0.15), a free shared IPv4 address and IPv6, and outbound bandwidth at about $0.02/GB. It is deployed with high availability and autoscaling off, so Fly does not add machines. Fly has no hard spending cap. Check the Usage page in the Fly dashboard. Destroying the app stops all charges.

## Update it

From a checkout of the branch to deploy, logged in with `fly auth login`:

```sh
git status                      # deploy only a clean, committed tree
fly deploy --app common-ground-demo --ha=false --remote-only --image-label "$(git rev-parse --short HEAD)"
```

Sessions on the volume are kept. To change a secret (Fly restarts the app with the new value):

```sh
sh scripts/set_fly_secrets.sh path/to/.env   # prompts for the password, copies the HUIT_* values
fly secrets deploy --app common-ground-demo
```

Changing `APP_PASSWORD` signs everyone out.

To seed more examples, use `scripts/seed_demo.py <url> <casino.json> <dialogue ids…>`. It reads the password from `APP_PASSWORD` or prompts for it. It refuses the team's reserved held-out and calibration dialogues (428, 350, 878, 580, 599, 814, 479, 733). Never run those through the system before their gold labels are frozen.

## Stop it

- Pause (no machine charges; the volume still bills about $0.15/mo): `fly scale count 0 --app common-ground-demo`. Resume with `fly scale count 1 --app common-ground-demo`.
- Remove it all, **including every saved session**: export anything worth keeping first, then run `fly apps destroy common-ground-demo`.

## How it's built

- `APP_PASSWORD` (`app/access.py`): when set, every page, static file and API route needs the login cookie, or HTTP Basic auth with the password (any username) for scripts. Only `/login` and the link-preview images (`og.png`, favicons) are public, so shared links still show a preview. API calls without a login get `401`, and pages redirect to the login form. When it is unset, nothing changes for local use. Tests: `tests/test_access.py`.
- `Dockerfile`: Python 3.12 slim with `requirements-lock.txt` only, one uvicorn worker (the file store and queue need a single process), `APP_MODE=live`, `DATA_DIR=/data`.
- `fly.toml`: one always-on machine, the `common_ground_data` volume at `/data`, HTTPS forced, and `ALLOWED_HOSTS=common-ground-demo.fly.dev`.
- Verified on November 24, 2026: unauthenticated requests are refused (pages `303` to the login, API `401`), the login works, the link preview image is public, `/api/config` reports `local_huit` ready without pyannote, a short typed turn was analyzed through HUIT, the microphone recorder module loads over HTTPS, and sessions survived a machine restart and a redeploy. A live two-person microphone recording was **not** run on the hosted copy, to save HUIT quota.
