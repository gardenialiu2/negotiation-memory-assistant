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
