"""Exercise real request serialization and manual-correction propagation with no API calls."""
import asyncio
import copy
import hashlib
import json

import httpx
import pytest

from app.manual_controls import human_corrections, MANUAL_INSTRUCTIONS, respect_manual_controls
from app.provider import Provider, PROMPT
from test_entry_controls import session  # shared synthetic API session fixture


def action(client, sid, changes, kind='agreement', rid='a1'):
    response = client.post(f'/api/sessions/{sid}/entry-controls', json=dict(
        target_type=kind, target_id=rid, changes=changes))
    response.raise_for_status()
    return response.json()


def capture_request(monkeypatch, state):
    monkeypatch.setenv('APP_MODE', 'live')
    monkeypatch.setenv('HUIT_API_KEY', 'test-only')
    monkeypatch.setenv('HUIT_MODEL', 'test-model')
    seen = []
    client_class = httpx.AsyncClient

    def handle(request):
        body = json.loads(request.read())
        seen.append(body)
        output = {k: state[k] for k in ('points', 'agreements')}
        return httpx.Response(200, json={'output': [{'content': [
            {'type': 'output_text', 'text': json.dumps(output)}]}]})

    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: client_class(
        **kwargs, transport=httpx.MockTransport(handle)))
    asyncio.run(Provider().analyze(state))
    body = seen[0]
    payload = json.loads(body['input'].split('Conversation data follows:\n', 1)[1])
    return body, payload


@pytest.mark.parametrize('changes,effective', [
    ({'placement': 'left'}, dict(type='point', speaker='Alex', deleted=False, completed=False)),
    ({'placement': 'right'}, dict(type='point', speaker='Jordan', deleted=False, completed=False)),
    ({'deleted': True}, dict(type='agreement', deleted=True, completed=False)),
    ({'completed': True}, dict(type='agreement', deleted=False, completed=True)),
    ({'completed': False, 'deleted': False}, dict(type='agreement', deleted=False, completed=False)),
])
def test_real_llm_request_includes_the_human_corrected_meaning(session, monkeypatch, changes, effective):
    client, sid, _ = session
    state = action(client, sid, changes)
    before = copy.deepcopy(state)
    body, payload = capture_request(monkeypatch, state)
    edit = payload['human_corrections'][0]
    assert edit['target_type'] == 'agreement' and edit['target_id'] == 'a1'
    assert edit['effective_entry'] == dict(text='Delivery Friday', **effective)
    assert edit['original_ledger_record']['evidence_ids'] == ['u1', 'u2']
    assert MANUAL_INSTRUCTIONS in body['instructions']
    assert state == before


def test_no_edits_keep_the_original_eval_prompt_and_payload(session, monkeypatch):
    client, sid, _ = session
    state = client.get(f'/api/sessions/{sid}').json()
    body, payload = capture_request(monkeypatch, state)
    assert body['instructions'] == PROMPT
    assert 'human_corrections' not in payload


def test_point_to_agreed_is_explicitly_human_confirmed_without_fabricated_evidence(session):
    client, sid, _ = session
    state = action(client, sid, {'placement': 'agreed'}, 'point', 'p1')
    edit = human_corrections(state)[0]
    assert edit['effective_entry']['type'] == 'agreement'
    assert edit['original_ledger_record']['evidence_ids'] == ['u1']
    assert state['points'][0]['status'] == 'unaddressed'
    assert state['points'][0]['response_ids'] == []


def test_manual_text_and_status_corrections_are_also_explicit_context(session):
    client, sid, _ = session
    client.post(f'/api/sessions/{sid}/corrections', json=dict(target_type='point', target_id='p1',
        changes={'description': 'Friday before noon'})).raise_for_status()
    state = client.get(f'/api/sessions/{sid}').json()
    edit = human_corrections(state)[0]
    assert edit['corrected_fields']['description'] == 'Friday before noon'
    assert edit['effective_entry']['text'] == 'Friday before noon'


def test_next_update_and_repair_receive_edits_and_stale_closure_cannot_win(session):
    client, sid, root = session
    model = client.app.state.provider
    calls = []

    async def stale(state):
        calls.append(copy.deepcopy(state))
        output = copy.deepcopy({k: state[k] for k in ('points', 'agreements')})
        # Even a model ignoring the correction cannot reclose this old agreement.
        output['agreements'][0]['status'] = 'current'
        output['points'][0].update(status='addressed', outcome='accepted', response_ids=['u2'])
        if len(calls) == 1:
            output['points'][0]['response_ids'] = ['missing']  # exercise repair too
        return output

    model.analyze = stale
    action(client, sid, {'placement': 'right'})
    result = client.post(f'/api/sessions/{sid}/review').json()
    assert result['status'] == 'idle' and len(calls) == 2
    assert all(c['entry_controls']['agreement:a1']['placement'] == 'right' for c in calls)
    assert all(c['agreements'][0]['status'] == 'withdrawn' for c in calls)
    assert result['agreements'][0]['status'] == 'withdrawn'
    assert result['points'][0]['status'] == 'unaddressed'
    log = [json.loads(line) for line in (root / sid / 'model_updates.jsonl').read_text().splitlines()]
    assert log[-1]['output']['agreements'][0]['status'] == 'current'  # raw output retained
    assert log[-1]['applied_output']['agreements'][0]['status'] == 'withdrawn'
    assert log[-1]['input']['human_corrections'][0]['effective_entry']['speaker'] == 'Jordan'
    assert log[-1]['human_corrections_used'] is True
    assert log[-1]['prompt_sha256'] == hashlib.sha256((PROMPT + MANUAL_INSTRUCTIONS).encode()).hexdigest()


def test_manual_change_invalidates_cached_review_and_undo_reaches_next_call(session):
    client, sid, _ = session
    model = client.app.state.provider
    calls = []
    analyze = model.analyze

    async def spy(state):
        calls.append(copy.deepcopy(state))
        return await analyze(state)

    model.analyze = spy
    client.post(f'/api/sessions/{sid}/review').raise_for_status()
    action(client, sid, {'deleted': True})
    client.post(f'/api/sessions/{sid}/review').raise_for_status()
    restored = action(client, sid, {'deleted': False})
    assert restored['entry_controls']['agreement:a1']['placement'] == 'agreed'
    client.post(f'/api/sessions/{sid}/review').raise_for_status()
    assert len(calls) == 3
    assert human_corrections(calls[-1])[0]['effective_entry']['deleted'] is False


def test_completion_never_invents_an_acceptance_or_reply(session):
    client, sid, _ = session
    state = action(client, sid, {'completed': True}, 'point', 'p1')
    ledger = copy.deepcopy({k: state[k] for k in ('points', 'agreements')})
    respect_manual_controls(ledger, state)
    assert ledger['points'][0]['status'] == 'unaddressed'
    assert ledger['points'][0]['response_ids'] == []


def test_autonomous_comparison_does_not_import_interactive_human_edits(session, tmp_path):
    from scripts.run_comparison import run_comparison
    client, sid, _ = session
    source = action(client, sid, {'deleted': True, 'completed': True})
    seen = []

    class Spy:
        mode = 'demo'
        model = 'test'

        async def analyze(self, state):
            seen.append(copy.deepcopy(state))
            return {'points': [], 'agreements': []}

    out = tmp_path / 'comparison'
    asyncio.run(run_comparison(source, Spy(), out))
    assert all(not s.get('entry_controls') and not human_corrections(s) for s in seen)
    assert json.loads((out / 'run.json').read_text())['human_corrections_used'] is False
