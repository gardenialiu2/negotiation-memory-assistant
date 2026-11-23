"""Imports validate the whole source and retain it across model failure/restart."""
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.transcript_import import parse_transcript
from test_backend import Fake


def test_text_and_export_syntax_preserve_turns():
    turns = parse_transcript('Alex: Friday?\n  Including delivery?\nJordan: Yes.', ['Alex', 'Jordan'])
    assert [u['text'] for u in turns] == ['Friday?\nIncluding delivery?', 'Yes.']
    assert turns[0]['start_ms'] == turns[0]['end_ms'] == 0
    exported = parse_transcript('[u1] Alex (1.5s): Friday?\n\n[u2] Jordan (2.0s): Yes.', ['Alex', 'Jordan'])
    assert [u['start_ms'] for u in exported] == [1500, 2000]


@pytest.mark.parametrize('content', [
    'Someone: Hello', 'Alex: Hello\nUnknown: Hi', 'Alex:',
    '[{"speaker":"Alex","text":"Hi","start_ms":true}]',
    '[{"speaker":"Alex","text":"Hi","start_ms":5,"end_ms":4}]',
    '[{"speaker":"Alex","text":"Hi","start_ms":5},{"speaker":"Jordan","text":"Hi","start_ms":2}]',
    '{"points": []}', '[invalid', 'Alex: ' + 'x' * (1024*1024),
])
def test_reject_ambiguous_or_invalid_source(content):
    with pytest.raises(ValueError):
        parse_transcript(content, ['Alex', 'Jordan'])


def test_preview_no_analysis_import_retry_persistence_and_duplicate_rejection(tmp_path):
    fake = Fake()
    calls = []
    analyze = fake.analyze
    async def track(state):
        calls.append(len(state['utterances']))
        return await analyze(state)
    fake.analyze = track
    client = TestClient(create_app(tmp_path, fake))
    state = client.post('/api/sessions', json={'participants':['Alex', 'Jordan']}).json()
    sid = state['id']
    content = json.dumps({'utterances': [
        {'speaker':'Alex','text':'Friday?', 'start_ms':100,'end_ms':200},
        {'speaker':'Jordan','text':'Agreed.', 'start_ms':200,'end_ms':300}]})
    url = f'/api/sessions/{sid}/transcript'
    assert len(client.post(url+'/preview', json={'content':content}).json()['utterances']) == 2
    assert calls == []
    assert client.get('/api/sessions/'+sid).json() == state
    fake.fail = True
    result = client.post(url, json={'content':content})
    assert result.status_code == 200
    assert result.json()['status'] == 'error'
    assert len(result.json()['utterances']) == 2
    assert calls == [2]
    assert client.post(url, json={'content':content}).status_code == 409
    fake.fail = False
    restarted = TestClient(create_app(tmp_path, fake))
    completed = restarted.post(f'/api/sessions/{sid}/retry').json()
    assert completed['processed_through'] == 'u2' and len(completed['utterances']) == 2
    assert completed['utterances'][1]['speaker'] == 'Jordan'
    assert completed['points'][1]['evidence_ids'] == ['u2']
    with zipfile.ZipFile(io.BytesIO(restarted.get(f'/api/sessions/{sid}/export').content)) as archive:
        assert archive.read('imported-transcript.txt').decode() == content


def test_invalid_tail_leaves_no_partial_transcript(tmp_path):
    client = TestClient(create_app(tmp_path, Fake()))
    sid = client.post('/api/sessions', json={'participants':['Alex','Jordan']}).json()['id']
    url = f'/api/sessions/{sid}/transcript'
    assert client.post(url, json={'content':'Alex: Hi\nUnknown: Hi'}).status_code == 422
    assert client.get('/api/sessions/'+sid).json()['utterances'] == []
    assert not (tmp_path/sid/'imported-transcript.txt').exists()


def test_exported_unknown_speech_roundtrips_without_guessing_or_becoming_citable(tmp_path):
    fake = Fake()
    inputs = []
    analyze = fake.analyze
    async def inspect(state):
        inputs.append(state)
        return await analyze(state)
    fake.analyze = inspect
    client = TestClient(create_app(tmp_path, fake))
    sid = client.post('/api/sessions', json={'participants': ['Alex', 'Jordan']}).json()['id']
    source = '[u1] Alex (0.0s): Friday?\n\n[u2] Unknown speaker (1.0s): Keep these uncertain words.\n\n[u3] Jordan (2.0s): Monday instead.'
    response = client.post(f'/api/sessions/{sid}/transcript', json={'content': source})
    assert response.status_code == 200 and response.json()['status'] == 'idle'
    assert response.json()['utterances'][1]['speaker'] == 'Unknown speaker'
    assert [u['id'] for u in inputs[-1]['utterances']] == ['u1', 'u3']
    assert inputs[-1]['context_utterances'][1]['text'] == 'Keep these uncertain words.'
    with zipfile.ZipFile(io.BytesIO(client.get(f'/api/sessions/{sid}/export').content)) as archive:
        text = archive.read('transcript.txt').decode()
        assert parse_transcript(text, ['Alex', 'Jordan'])[1]['speaker'] == 'Unknown speaker'
        assert parse_transcript(archive.read('state.json').decode(), ['Alex', 'Jordan'])[1]['text'] == 'Keep these uncertain words.'
