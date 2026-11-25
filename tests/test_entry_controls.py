"""Human card actions persist independently of model ledger replacements."""
import copy
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from app.main import create_app


class LedgerModel:
    mode = 'demo'
    model = 'test'

    async def analyze(self, state):
        return copy.deepcopy({k: state[k] for k in ('points', 'agreements')})


@pytest.fixture
def session(tmp_path):
    app = create_app(tmp_path, LedgerModel())
    client = TestClient(app)
    state = client.post('/api/sessions', json={'participants': ['Alex', 'Jordan']}).json()
    state['utterances'] = [dict(id=f'u{i}', speaker=s, text=t, start_ms=i*1000, end_ms=(i+1)*1000)
        for i, s, t in [(1, 'Alex', 'Delivery Friday?'), (2, 'Jordan', 'Yes, Friday works.')]]
    state['points'] = [dict(id='p1', description='Delivery Friday', speaker='Alex',
        status='unaddressed', evidence_ids=['u1'], response_ids=[], contests=[])]
    state['agreements'] = [dict(id='a1', terms='Delivery Friday', status='current',
        evidence_ids=['u1', 'u2'], point_ids=['p1'])]
    app.state.store.save(state)
    return client, state['id'], tmp_path


@pytest.mark.parametrize('target_type,target_id', [('point', 'p1'), ('agreement', 'a1')])
def test_move_complete_delete_survive_analysis_restart_and_export(session, target_type, target_id):
    client, sid, root = session
    url = f'/api/sessions/{sid}/entry-controls'
    key = f'{target_type}:{target_id}'
    for changes in [{'placement': 'right'}, {'completed': True}, {'deleted': True}]:
        response = client.post(url, json=dict(target_type=target_type, target_id=target_id, changes=changes))
        assert response.status_code == 200
    expected = dict(placement='right', completed=True, deleted=True)
    # A fresh model prediction must not resurrect, move or uncomplete the card.
    reviewed = client.post(f'/api/sessions/{sid}/review').json()
    assert reviewed['status'] == 'idle'
    assert reviewed['entry_controls'][key] == expected
    restored = TestClient(create_app(root, LedgerModel())).get(f'/api/sessions/{sid}').json()
    assert restored['entry_controls'][key] == expected
    with zipfile.ZipFile(io.BytesIO(client.get(f'/api/sessions/{sid}/export').content)) as archive:
        assert json.loads(archive.read('state.json'))['entry_controls'][key] == expected
    log = [json.loads(line) for line in (root / sid / 'corrections.jsonl').read_text().splitlines()]
    assert len(log) == 3 and log[-1]['after'] == expected
    # Undo and reopening preserve the chosen column.
    undone = client.post(url, json=dict(target_type=target_type, target_id=target_id,
        changes=dict(deleted=False, completed=False))).json()
    assert undone['entry_controls'][key] == dict(placement='right', completed=False, deleted=False)


@pytest.mark.parametrize('changes', [{}, {'placement': 'other'}, {'completed': 'true'},
    {'deleted': 1}, {'speaker': 'Unknown'}, {'completed': None}])
def test_invalid_action_does_not_change_saved_session(session, changes):
    client, sid, _ = session
    response = client.post(f'/api/sessions/{sid}/entry-controls', json=dict(
        target_type='agreement', target_id='a1', changes=changes))
    assert response.status_code == 422
    assert not client.get(f'/api/sessions/{sid}').json().get('entry_controls')


def test_unknown_entry_is_not_created(session):
    client, sid, _ = session
    assert client.post(f'/api/sessions/{sid}/entry-controls', json=dict(
        target_type='point', target_id='missing', changes={'deleted': True})).status_code == 404
