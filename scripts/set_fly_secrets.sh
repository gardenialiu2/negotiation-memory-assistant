#!/bin/sh
# Copy the HUIT settings from a local .env into Fly secrets and set the shared demo password.
# Nothing is printed; the password is typed without echo. Run it yourself, in your own terminal:
#   sh scripts/set_fly_secrets.sh path/to/.env
set -eu
ENV_FILE=${1:-.env}
APP=${FLY_APP:-common-ground-demo}
printf 'Shared demo password (not shown): '
stty -echo; read -r PASSWORD; stty echo; printf '\n'
[ -n "$PASSWORD" ] || { echo 'Password cannot be empty.'; exit 1; }
{ grep -E '^(HUIT_API_KEY|HUIT_MODEL|HUIT_TRANSCRIPTION_MODEL)=' "$ENV_FILE"; printf 'APP_PASSWORD=%s\n' "$PASSWORD"; } \
  | fly secrets import --app "$APP" --stage >/dev/null
echo "Staged secrets for $APP:"; fly secrets list --app "$APP"
