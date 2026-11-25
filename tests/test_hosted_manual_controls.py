"""Combined hosted-login and manual-ledger route regression."""
from fastapi.testclient import TestClient
from app.main import create_app
from test_backend import Fake


def test_manual_controls_require_login_and_persist_after_authenticated_analysis(tmp_path, monkeypatch):
    monkeypatch.setenv('APP_PASSWORD', 'synthetic-test-password')
    app = create_app(tmp_path, Fake())
    client = TestClient(app, follow_redirects=False)
    assert client.post('/login', data={'password': 'synthetic-test-password'}).status_code == 303
    sid = client.post('/api/sessions', json={'participants': ['Alex', 'Jordan']}).json()['id']
    client.post(f'/api/sessions/{sid}/utterances', json={
        'speaker': 'Alex', 'text': 'Friday delivery?', 'start_ms': 0, 'end_ms': 1000}).raise_for_status()
    data = {'target_type': 'point', 'target_id': 'p1', 'changes': {'placement': 'right', 'completed': True}}
    anonymous = TestClient(app, follow_redirects=False)
    assert anonymous.post(f'/api/sessions/{sid}/entry-controls', json=data).status_code == 401
    assert not app.state.store.read(sid).get('entry_controls')
    client.post(f'/api/sessions/{sid}/entry-controls', json=data).raise_for_status()
    reviewed = client.post(f'/api/sessions/{sid}/review').json()
    assert reviewed['status'] == 'idle'
    assert reviewed['entry_controls']['point:p1'] == {'placement': 'right', 'completed': True}
