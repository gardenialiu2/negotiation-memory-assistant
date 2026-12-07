#!/bin/sh
# Run in the Mac's regular Terminal when the development sandbox cannot download packages.
set -eu
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
printf '\nInstalling Pyannote and checking dependencies...\n'
.venv/bin/python -m pip install -r requirements-diarization.txt
.venv/bin/python -m pip check
printf '\nChecking model access and downloading model files...\n'
.venv/bin/python - <<'PY'
import os
from pathlib import Path
from dotenv import load_dotenv, set_key
load_dotenv('.env')
# Use only the explicit app credential, not an unrelated cached account login.
token = os.getenv('HF_TOKEN')
model = os.getenv('PYANNOTE_MODEL_PATH') or 'pyannote/speaker-diarization-community-1'
if not token and not os.getenv('PYANNOTE_MODEL_PATH'):
    raise SystemExit('Model access is needed. Accept conditions at https://huggingface.co/pyannote/speaker-diarization-community-1 and put a Hugging Face read token in .env as HF_TOKEN.')
from pyannote.audio import Pipeline
try:
    pipeline = Pipeline.from_pretrained(model, token=token)
    if pipeline is None:
        raise ValueError('Model was not loaded')
except Exception:
    raise SystemExit('Could not load the model. Check your connection and Hugging Face model access: https://huggingface.co/pyannote/speaker-diarization-community-1 . If access is gated, accept the conditions while signed into the account that owns your token, then rerun this launcher.') from None
# Do not modify other server settings or place tokens in tracked files.
set_key('.env', 'AUDIO_PIPELINE', 'local_huit')
print('Pyannote model loaded. New sessions use Pyannote + HUIT.')
PY
printf '\nRunning integration tests...\n'
.venv/bin/python -m pytest -q
node --test tests/frontend_audio.test.cjs
printf '\nGenerating a two-voice synthetic recording for actual model inference...\n'
mkdir -p sessions
test_root=$(mktemp -d sessions/speaker-check.XXXXXX)
if .venv/bin/python scripts/prepare_speaker_fixture.py --output "$test_root/fixture"; then
  fixture_dir="$test_root/fixture"
else
  printf '\nSystem speech synthesis was unavailable. Using labeled public Pyannote tutorial speech...\n'
  .venv/bin/python scripts/prepare_public_speaker_fixture.py --output "$test_root/public"
  fixture_dir="$test_root/public/fixture"
fi
printf '\nRunning actual speaker detection; this does not call HUIT...\n'
PYANNOTE_RUN_MODEL_TESTS=1 PYANNOTE_TEST_AUDIO_DIR="$fixture_dir" \
  .venv/bin/python -m pytest tests/test_pyannote_model.py -q -s \
  --junitxml="$test_root/pyannote-model-test.xml"
printf '\nSetup and synthetic speaker test passed. Results: %s\n' "$test_root"
printf 'Restart the app, create a new session, and rehearse with two real people.\n'
