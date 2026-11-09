import asyncio
import json
import pytest
from scripts.run_comparison import checkpoint_indices, run_comparison

class Spy:
    model = 'mock'
    mode = 'demo'
    def __init__(self): self.calls = []
    async def analyze(self, state):
        self.calls.append(state)
        return {'points': [{'id': 'p1', 'description': 'Request', 'speaker': 'A', 'status': 'unaddressed', 'evidence_ids': ['u1'], 'response_ids': [], 'needs_review': True}], 'agreements': []}


def test_prefix_isolation_and_no_baseline_memory(tmp_path):
    provider = Spy()
    source = {'participants':['A','B'], 'context':'Shared', 'utterances':[
        {'id':f'u{i}', 'speaker':'A', 'text':str(i)} for i in range(1, 7)]}
    out = tmp_path/'run'
    result = asyncio.run(run_comparison(source, provider, out))
    assert [len(c['utterances']) for c in provider.calls] == [1,2,2,3,4,4,5,6,6]
    assert all(provider.calls[i]['points'] == [] for i in [2,5,8])
    assert [r['through_utterance_id'] for r in result['ledger']] == ['u2','u4','u6']
    assert json.loads((out/'run.json').read_text())['human_corrections_used'] is False
    with pytest.raises(FileExistsError): asyncio.run(run_comparison(source, provider, out))


def test_short_checkpoints():
    assert checkpoint_indices(1) == [1]
    with pytest.raises(ValueError): checkpoint_indices(0)


class LinkSpy(Spy):
    """Each turn raises a point contesting the previous speaker's; the first two turns agree."""
    def __init__(self, bad=False):
        super().__init__()
        self.bad = bad
    async def analyze(self, state):
        self.calls.append(state)
        turns = state['utterances']
        points = [{'id': f'p{i}', 'description': u['text'], 'speaker': u['speaker'], 'status': 'unaddressed',
                   'evidence_ids': [u['id']], 'response_ids': [], 'needs_review': False,
                   'contests': [f'p{i-2 if self.bad else i-1}'] if i > 2 else []} for i, u in enumerate(turns, 1)]
        agreements = [{'id': 'a1', 'terms': '1 and 2', 'evidence_ids': ['u1', 'u2'], 'status': 'current',
                       'point_ids': ['p1', 'p2'], 'needs_review': False}] if len(turns) > 1 else []
        return {'points': points, 'agreements': agreements}


def alternating(n):
    return {'participants': ['A', 'B'], 'context': '', 'utterances': [
        {'id': f'u{i}', 'speaker': 'AB'[(i - 1) % 2], 'text': str(i)} for i in range(1, n + 1)]}


def test_links_carry_into_checkpoints_and_score(tmp_path):
    from app.evaluation import evaluate
    source = alternating(4)
    result = asyncio.run(run_comparison(source, LinkSpy(), tmp_path / 'run'))
    for system in ('ledger', 'baseline'):
        final = result[system][-1]
        assert [p['contests'] for p in final['points']] == [[], [], ['p2'], ['p3']]
        assert final['agreements'][0]['point_ids'] == ['p1', 'p2']
    matches = [{'checkpoint_id': s['checkpoint_id'], 'reviewed': True, 'points': [], 'agreements': []} for s in result['ledger']]
    evaluate({'transcript': source['utterances'], 'gold': result['ledger'], 'predictions': result['baseline'], 'matches': matches})


def test_same_speaker_contest_stops_comparison(tmp_path):
    with pytest.raises(ValueError, match='same speaker'):
        asyncio.run(run_comparison(alternating(4), LinkSpy(bad=True), tmp_path / 'run'))
