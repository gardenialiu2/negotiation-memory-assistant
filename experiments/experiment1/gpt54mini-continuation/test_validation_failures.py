"""Offline checks for rejected updates, later recovery, and saved-call replay."""
import asyncio,contextlib,copy,importlib.util,io,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('continuation',Path(__file__).with_name('run_e1.py'))
R=importlib.util.module_from_spec(spec);spec.loader.exec_module(R)

class StopBeforeNetwork(Exception):pass

class ValidationFailureTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  _,cls.compare,_=R.boot()

 def test_original_failure_replays_then_stops_before_any_new_model_call(self):
  class NoNetwork:
   mode='live';model=R.MODEL
   async def analyze(self,state):
    self.seen=copy.deepcopy(state);raise StopBeforeNetwork()
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);provider=NoNetwork()
   journal=R.JournalProvider(provider,root/'calls.jsonl',R.seed_calls('casino-350'))
   with self.assertRaises(StopBeforeNetwork):
    asyncio.run(type(self).compare(R.read(R.TASK/'inputs/casino-350.json'),journal,root/'out',single_call_baseline=True,continue_validation_failures=True))
   self.assertEqual(len(provider.seen['utterances']),9)
   failed=R.read(root/'out/ledger_failures.json')
   self.assertEqual(len(failed),1);self.assertEqual(failed[0]['through_utterance_id'],'u8')
   p4=next(p for p in provider.seen['points'] if p['id']=='p4')
   self.assertEqual((p4['status'],p4['outcome']),('unaddressed','pending'))
   import shutil
   shutil.copy2(root/'calls.jsonl',root/'out/model_calls.jsonl')
   self.assertEqual(len(R.committed_cache(root/'out')),10)

 def test_checkpoint_failure_is_stale_and_later_valid_update_recovers(self):
  source={'participants':['A','B'],'utterances':[
   {'id':'u1','speaker':'A','text':'Deliver Friday?'},
   {'id':'u2','speaker':'B','text':'No, Friday is impossible.'},
   {'id':'u3','speaker':'A','text':'Okay, leave it there.'}]}
  point={'id':'p1','description':'Friday delivery','speaker':'A','status':'unaddressed','outcome':'pending','issue_id':'delivery','evidence_ids':['u1'],'response_ids':[],'contests':[],'needs_review':True}
  class Fake:
   mode='live';model=R.MODEL
   def __init__(self):self.calls=[]
   async def analyze(self,state):
    self.calls.append(copy.deepcopy(state));n=len(state['utterances']);p=copy.deepcopy(point)
    if n>=2:p.update(status='partially_addressed' if n==2 else 'addressed',outcome='rejected',response_ids=['u2'])
    return {'points':[p],'agreements':[]}
  with tempfile.TemporaryDirectory() as d:
   fake=Fake();out=Path(d)/'out'
   result=asyncio.run(type(self).compare(source,fake,out,single_call_baseline=True,continue_validation_failures=True))
   failures=R.read(out/'ledger_failures.json');self.assertEqual(len(failures),1)
   self.assertEqual(len(result['ledger']),3);self.assertEqual(len(result['baseline']),2)
   self.assertEqual(len(R.read(out/'baseline_failures.json')),1)
   stale=result['ledger'][1];self.assertFalse(stale['update_succeeded'])
   self.assertEqual(stale['processed_through_utterance_id'],'u1')
   self.assertEqual(stale['points'][0]['status'],'unaddressed')
   later=result['ledger'][2];self.assertTrue(later['update_succeeded'])
   self.assertEqual(later['points'][0]['outcome'],'rejected')
   self.assertEqual(later['prior_failed_update_ids'],['u2'])
   self.assertEqual(sum(len(x['utterances'])==2 for x in fake.calls),3) # primary + repair + one baseline

 def test_seeded_failure_survives_interruption_and_all_five_finish(self):
  _,compare,metadata=R.boot()
  class Fake:
   mode='live';model=R.MODEL
   def __init__(self):self.inputs=[]
   async def analyze(self,state):
    self.inputs.append(copy.deepcopy(state))
    if len(self.inputs)==4:raise ConnectionError('offline interruption')
    return {'points':copy.deepcopy(state['points']),'agreements':copy.deepcopy(state['agreements'])}
  provider=Fake()
  with tempfile.TemporaryDirectory() as d:
   results=Path(d)
   with patch.object(R,'RESULTS',results),patch.object(R,'boot',return_value=(provider,compare,metadata)),patch.object(R,'package',return_value=results/'offline.zip'),patch.dict(os.environ,{'HUIT_API_KEY':'offline-test'}),contextlib.redirect_stdout(io.StringIO()):
    self.assertEqual(asyncio.run(R.run_batch()),1)
    self.assertEqual(len(provider.inputs[0]['utterances']),9)
    self.assertEqual(asyncio.run(R.run_batch()),2)
    status=R.read(results/'batch_status.json')
    self.assertEqual(status['status'],'completed_with_validation_failures')
    self.assertEqual(sum(x['ledger_checkpoints'] for x in status['conversations']),15)
    self.assertEqual(sum(x['baseline_checkpoints'] for x in status['conversations']),15)
    self.assertEqual(sum(len(x['ledger_failures']) for x in status['conversations']),1)
    self.assertEqual(status['conversations'][0]['ledger_failures'][0]['through_utterance_id'],'u8')
    self.assertEqual(len(provider.inputs),81) # 80 new calls, one interrupted request, ten seeded calls
    calls=len(provider.inputs);self.assertEqual(asyncio.run(R.run_batch()),2)
    self.assertEqual(len(provider.inputs),calls)

if __name__=='__main__':unittest.main()
