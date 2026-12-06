"""Offline resume/recording checks. Never calls the model gateway."""
import asyncio,contextlib,copy,importlib.util,io,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('e1_runner',Path(__file__).with_name('run_e1.py'));R=importlib.util.module_from_spec(spec);spec.loader.exec_module(R)

class FakeProvider:
 mode='live';model='gpt-5.4-mini'
 def __init__(self,fail_at=None):self.inputs=[];self.fail_at=fail_at
 async def analyze(self,state):
  self.inputs.append(copy.deepcopy(state))
  if len(self.inputs)==self.fail_at:raise ConnectionError('offline simulated interruption')
  return {'points':[],'agreements':[]}

class RunnerTests(unittest.TestCase):
 def test_cached_call_is_deep_copied_and_mismatch_cannot_contact_provider(self):
  with tempfile.TemporaryDirectory() as folder:
   provider=FakeProvider();state={'utterances':[{'id':'u1'}]};raw={'points':[],'agreements':[]}
   cache=[{'input':copy.deepcopy(state),'output':copy.deepcopy(raw)}]
   journal=R.JournalProvider(provider,Path(folder)/'calls.jsonl',cache)
   result=asyncio.run(journal.analyze(state));result['points'].append('mutation')
   self.assertEqual(cache[0]['output'],raw);self.assertEqual(provider.inputs,[])
   bad=R.JournalProvider(provider,Path(folder)/'bad.jsonl',cache)
   with self.assertRaisesRegex(ValueError,'mismatch'):asyncio.run(bad.analyze({'utterances':[]}))
   self.assertEqual(provider.inputs,[])

 def test_committed_cache_keeps_successful_repair_but_excludes_failed_update(self):
  with tempfile.TemporaryDirectory() as folder:
   p=Path(folder);requests=[{'attempts':[{'invalid':True},{'points':[],'agreements':[]}],'applied_output':{'points':[],'agreements':[]}}]
   calls=[{'input':{'call':i},'output':{'raw':i}} for i in range(3)]
   (p/'requests.jsonl').write_text('\n'.join(json.dumps(x) for x in requests))
   (p/'model_calls.jsonl').write_text('\n'.join(json.dumps(x) for x in calls))
   self.assertEqual(R.committed_cache(p),calls[:2])

 def test_all_five_resume_to_thirty_snapshots_without_rebuying_applied_calls(self):
  _,compare,metadata=R.boot();provider=FakeProvider(fail_at=5)
  with tempfile.TemporaryDirectory() as folder:
   results=Path(folder)
   with patch.object(R,'RESULTS',results),patch.object(R,'seed_calls',return_value=[]),patch.object(R,'boot',return_value=(provider,compare,metadata)),patch.object(R,'package',return_value=results/'offline.zip'),patch.dict(os.environ,{'HUIT_API_KEY':'offline-test'}),contextlib.redirect_stdout(io.StringIO()):
    self.assertEqual(asyncio.run(R.run_batch()),1)
    status=R.read(results/'batch_status.json');self.assertEqual(status['status'],'blocked')
    first=sorted((results/'casino-350/attempts').glob('*'))[-1]
    self.assertEqual(len(R.committed_cache(first/'output')),4)
    self.assertEqual(asyncio.run(R.run_batch()),0)
    status=R.read(results/'batch_status.json');self.assertEqual(status['status'],'completed')
    self.assertEqual(sum(x['ledger_checkpoints'] for x in status['conversations']),15)
    self.assertEqual(sum(x['baseline_checkpoints'] for x in status['conversations']),15)
    self.assertEqual(len(provider.inputs),90) # 89 successful calls + 1 failed call.
    calls_before=len(provider.inputs)
    self.assertEqual(asyncio.run(R.run_batch()),0)
    self.assertEqual(len(provider.inputs),calls_before)

if __name__=='__main__':unittest.main()
