"""Opt-in test of the actual Pyannote model, with no HUIT calls.

PYANNOTE_RUN_MODEL_TESTS=1 PYANNOTE_TEST_AUDIO_DIR=sessions/pyannote-smoke \
  .venv/bin/python -m pytest tests/test_pyannote_model.py -q -s

When explicitly enabled, missing dependencies/model/fixture fail rather than skip.
"""
import array
import json
import os
from pathlib import Path
import sys
import time

import pytest

from app.audio_pipeline import AudioPipelines, current_spans, read_wav, reference_audio


@pytest.mark.skipif(os.getenv('PYANNOTE_RUN_MODEL_TESTS') != '1', reason='Opt-in actual Pyannote model test; see docs/automatic-speakers.md')
def test_actual_pyannote_separates_labeled_two_voice_fixture():
    from dotenv import load_dotenv
    load_dotenv()
    import torch  # Import failure is intentional when an explicitly requested test lacks dependencies.
    from pyannote.audio import Pipeline
    del torch, Pipeline
    root = Path(os.environ['PYANNOTE_TEST_AUDIO_DIR'])
    fixture = json.loads((root/'fixture.json').read_text())
    rate, pcm, durations, prefix = reference_audio(root, root/'conversation.wav')
    engine = AudioPipelines(None)
    started = time.perf_counter()
    spans = current_spans(engine._local_spans(rate, pcm), durations, prefix)
    elapsed = time.perf_counter()-started
    original_rate, original = read_wav(root/'conversation.wav')
    assert original_rate == rate
    samples = array.array('h', original)
    if sys.byteorder != 'little': samples.byteswap()
    scores = []
    for turn in fixture['turns']:
        voiced = correct = 0
        # Score only energetic 20ms frames in known source turns; skip silence.
        for offset in range(round(turn['start']*rate), round(turn['end']*rate), max(1, rate//50)):
            frame = samples[offset:offset+rate//50]
            if not frame or sum(x*x for x in frame)/len(frame) < (32768*0.005)**2:
                continue
            voiced += 1
            midpoint = (offset+len(frame)/2)/rate
            if any(s['speaker'] == turn['speaker'] and s['start'] <= midpoint < s['end'] for s in spans):
                correct += 1
        assert voiced > 0, 'Fixture turn has no scoreable speech'
        scores.append(correct/voiced)
    print(json.dumps({'synthetic': fixture.get('synthetic', False), 'assembled': fixture.get('assembled', False), 'seconds_including_model_load': elapsed,
                      'audio_seconds': durations[2], 'per_turn_correct_voiced_frame_fraction': scores}))
    # A smoke threshold for clear, distinct voices; not a population accuracy claim.
    assert min(scores) >= 0.75, f'Speaker assignment smoke check failed: {scores}'
    assert {s['speaker'] for s in spans} == {0, 1}
