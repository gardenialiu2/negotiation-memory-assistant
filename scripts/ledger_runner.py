"""Shared helpers for experiments 2 and 3: drive the real app pipeline in-process.

Turns are posted through POST /api/sessions/{sid}/utterances, so every update uses the
same analyze() path as the product (validation, one repair retry, close_settled, logging).
Every update is appended to the session's model_updates.jsonl and snapshots.jsonl.
No human corrections are used. Provider/mode/model come from the environment (.env).
"""
import copy
import json
import re
import shutil
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
load_dotenv()
from fastapi.testclient import TestClient
from app.main import create_app, validate_prediction, recover_response_citations, drop_invalid_links
from app.provider import Provider, PROMPT_VERSION


class LoggingProvider(Provider):
    """Provider that appends the real exception behind the app's generic 'Processing failed' message."""
    error_log = None

    async def analyze(self, state):
        try:
            return await super().analyze(state)
        except Exception as exc:
            if self.error_log:
                import time, traceback
                with open(self.error_log, 'a') as f:
                    f.write(json.dumps({'t': time.strftime('%H:%M:%S'), 'type': type(exc).__name__, 'msg': str(exc)[:300],
                                        'n_utterances': len(state.get('utterances', []))}) + '\n')
            raise


def make_client(data_dir, provider=None):
    provider = provider or LoggingProvider()
    provider.error_log = str(Path(data_dir).parent / 'provider_errors.jsonl') if hasattr(provider, 'error_log') else None
    app = create_app(data_dir=str(data_dir), provider=provider)
    return TestClient(app), provider


def new_session(client, participants, context=''):
    r = client.post('/api/sessions', json={'participants': participants, 'context': context})
    r.raise_for_status()
    return r.json()['id']


def post_turn(client, sid, speaker, text, index):
    r = client.post(f'/api/sessions/{sid}/utterances',
                    json={'speaker': speaker, 'text': text, 'start_ms': index * 1000, 'end_ms': index * 1000 + 900})
    r.raise_for_status()
    state = r.json()
    return state


def run_turns(client, sid, turns, start_index=0):
    """Post turns one at a time; return the state after each update (one dict per turn)."""
    states = []
    for i, t in enumerate(turns, start_index):
        s = post_turn(client, sid, t['speaker'], t['text'], i)
        states.append({'status': s['status'], 'last_error': s.get('last_error'),
                       'utterance_id': s['utterances'][-1]['id'],
                       'points': copy.deepcopy(s['points']), 'agreements': copy.deepcopy(s['agreements'])})
    return states


def fork_session(store_root, sid):
    """Copy a saved session (state + logs) to a new session id. Both copies then diverge."""
    root = Path(store_root)
    new = uuid.uuid4().hex
    shutil.copytree(root / sid, root / new)
    for name in ('state.json', 'session.json'):
        p = root / new / name
        d = json.loads(p.read_text())
        d['id'] = new
        p.write_text(json.dumps(d, ensure_ascii=False, indent=2))
    return new


def read_state(store_root, sid):
    return json.loads((Path(store_root) / sid / 'state.json').read_text())


def write_state(store_root, sid, state):
    (Path(store_root) / sid / 'state.json').write_text(json.dumps(state, ensure_ascii=False, indent=2))


def norm(text):
    text = re.sub(r'(?<=\d),(?=\d)', '', str(text).lower())  # 1,500 == 1500
    return re.sub(r'[^a-z0-9$%.]+', ' ', text).strip()


def has_all(text, keywords):
    t = norm(text)
    return all(norm(k) in t for k in keywords)


def current_agreements(agreements):
    return [a for a in agreements if a.get('status') == 'current']


def run_metadata(provider):
    return {'prompt_version': PROMPT_VERSION, 'mode': provider.mode, 'model': provider.model,
            'human_corrections_used': False,
            'warning': 'DEMO/FAKE PROVIDER: pipeline check only, not evidence' if provider.mode == 'demo' else None}


async def analyze_with_repair(provider, state, drop_links=True):
    """One model update for a ledger `state`, with the same single validation-repair retry as
    app.main.analyze(). Returns the validated {points, agreements}. Used by the offline comparison
    and the baseline so both systems face the same plumbing as the live app."""
    request = dict(copy.deepcopy(state), context_utterances=copy.deepcopy(state['utterances']), final_review=False)
    raw = await provider.analyze(copy.deepcopy(request))
    try:
        return validate_prediction(raw, state)
    except ValueError as invalid:
        repair = dict(copy.deepcopy(request), validation_feedback={
            'error': str(invalid), 'rejected_output': raw,
            'instruction': 'Return a complete corrected ledger. Use only actual supporting utterances; keep unsupported points unaddressed.'})
        raw = await provider.analyze(repair)
        conservative = recover_response_citations(raw, state)
        if drop_links:  # live-app behavior; strict callers (run_comparison) let a bad link stop the run
            drop_invalid_links(conservative)
        return validate_prediction(conservative, state)
