# Negotiation Memory Assistant

Local shared conversation record for CS 2822R. Tracks points, responses, and explicit agreements with transcript evidence.

## Run

Use Python 3.12+. Run `./launch.command`, then open http://127.0.0.1:8000. The first launch installs dependencies in `.venv`.

The default mode is **demo**: synthetic interpretation for interface checks, not actual LLM analysis or evaluation evidence. For HUIT, copy `.env.example` to `.env`, set `APP_MODE=live`, and supply your authorized key and model IDs locally. Never commit credentials. Live audio and transcript text are sent to HUIT; local hosting does not mean offline processing. Model access and transcription quality require a real account smoke test.

## Remote access

To open one laptop's running app from other laptops, run a Cloudflare quick tunnel and start the app with `ALLOWED_HOSTS=<tunnel hostname>`. See `docs/remote-access.md` for the steps and what to check before sharing the link. The link has no login, and it works only while the host laptop is running both processes.

## Development

Run `.venv/bin/python -m pytest`. See `docs/implementation.md` for scope, behavior, and validation, and `docs/evaluation.md` for accuracy evaluation.

Real recordings and transcripts belong in `sessions/`, which is excluded from Git. Synthetic fixtures alone belong in `examples/`.
