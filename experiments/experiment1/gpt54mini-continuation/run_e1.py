"""Separate E1 continuation: record invalid updates and retain last valid state."""
from __future__ import annotations
import argparse,asyncio,copy,fcntl,hashlib,json,os,shutil,sys,zipfile
from datetime import datetime,timezone
from pathlib import Path

TASK=Path(__file__).resolve().parent
RESULTS=TASK/'results'
IDS=['casino-350','casino-878','casino-580','casino-599','casino-814']
MODEL='gpt-5.4-mini'
def seed_calls(cid):return read(TASK/'provenance/seed-model-calls.json') if cid=='casino-350' else []
def now():return datetime.now(timezone.utc).isoformat()
def read(path):return json.loads(path.read_text())
def write(path,value):
 path.parent.mkdir(parents=True,exist_ok=True)
 temp=path.with_suffix(path.suffix+'.tmp');temp.write_text(json.dumps(value,indent=2,ensure_ascii=False));temp.replace(path)
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def check_freeze():
 manifest=read(TASK/'manifest.json')
 for relative,expected in manifest['sha256'].items():
  if hashlib.sha256((TASK/relative).read_bytes()).hexdigest()!=expected:
   raise ValueError('Frozen file changed: '+relative+'. Do not mix altered code or transcripts into this batch.')
 return manifest

def committed_cache(attempt):
 """Reuse raw calls belonging to fully logged updates, including recorded failures.

 Logged validation failures are replayed without buying new attempts. Unfinished
 network requests can be retried on an explicit resume.
 """
 requests=attempt/'requests.jsonl';calls=attempt/'model_calls.jsonl'
 if not requests.exists():return []
 records=[json.loads(x) for x in requests.read_text().splitlines()]
 count=sum(len(x['attempts']) for x in records)
 events=[json.loads(x) for x in calls.read_text().splitlines()] if calls.exists() else []
 successful=[x for x in events if 'output' in x]
 if len(successful)<count:raise ValueError('Incomplete call journal; do not guess cached outputs.')
 return successful[:count]

class JournalProvider:
 def __init__(self,provider,path,cache=(),progress=None):
  self.provider=provider;self.mode=provider.mode;self.model=provider.model
  self.path=path;self.cache=list(cache);self.index=0;self.new_calls=0;self.progress=progress
 async def analyze(self,state):
  before=copy.deepcopy(state);cached=self.index<len(self.cache)
  event={'call':self.index+1,'started_at':now(),'input':before,'input_sha256':digest(before),'cached':cached}
  try:
   if cached:
    saved=self.cache[self.index]
    if saved['input']!=before:raise ValueError('Cached input mismatch; stopped before a new model call.')
    result=copy.deepcopy(saved['output'])
   else:
    self.new_calls+=1
    print(f"  New model call {self.new_calls}: prefix {len(before['utterances'])}"+(' (bounded repair)' if before.get('validation_feedback') else ''),flush=True)
    result=await self.provider.analyze(copy.deepcopy(before))
   event['output']=copy.deepcopy(result);self.index+=1
   return result
  except Exception as exc:
   event['error_type']=type(exc).__name__
   raise
  finally:
   event['finished_at']=now()
   with self.path.open('a') as f:f.write(json.dumps(event,ensure_ascii=False)+'\n');f.flush()
   if self.progress:self.progress(self)

def package():
 """Only explicit evaluation folders; never include .env or credentials."""
 out=TASK/'e1-gpt54mini-results.zip';temp=TASK/'e1-gpt54mini-results.zip.tmp'
 with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
  for folder in ['results','inputs','frozen_runtime','provenance']:
   for p in sorted((TASK/folder).rglob('*')):
    if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.tmp':z.write(p,p.relative_to(TASK))
  for n in ['manifest.json','run_e1.py','README.md','run.command','test_runner.py','test_validation_failures.py']:
   z.write(TASK/n,n)
 temp.replace(out);return out

def boot():
 from dotenv import load_dotenv
 repo=Path(os.environ.get('E1_REPO_DIR',str(TASK.parents[1]/'negotiation-memory-assistant')))
 if (repo/'.env').exists():load_dotenv(repo/'.env',override=False)
 os.environ['APP_MODE']='live';os.environ['HUIT_MODEL']=MODEL
 os.environ['DATA_DIR']=str(TASK/'app_sessions')
 sys.path.insert(0,str(TASK/'frozen_runtime'))
 from app.provider import Provider,PROMPT,PROMPT_VERSION
 from run_comparison import run_comparison
 from e1_metadata import ledger_run_metadata
 assert PROMPT_VERSION=='ledger-v8'
 return Provider(),run_comparison,ledger_run_metadata

def usable_completed(entry):
 if not entry or entry.get('status') not in ['completed','completed_with_validation_failures']:return False
 p=Path(entry['output_path'])
 run=read(p/'run.json')
 if run['model']!=MODEL or run['prompt_version']!='ledger-v8':raise ValueError('Completed output has unexpected model or prompt.')
 for arm in ['ledger','baseline']:
  snapshots=read(p/f'{arm}_predictions.json')
  if len(snapshots)!=entry[arm+'_checkpoints']:raise ValueError('Completed prediction count mismatch.')
 return True

async def run_batch():
 manifest=check_freeze();provider,compare,metadata=boot()
 if not os.getenv('HUIT_API_KEY'):raise ValueError('HUIT_API_KEY is missing. Existing negotiation-memory-assistant/.env or environment is required.')
 settings=metadata(provider)
 print('E1 model: '+settings['model']+'; prompt: '+settings['prompt_version']+'; five held-out transcripts.',flush=True)
 from importlib.metadata import version,PackageNotFoundError
 versions={}
 for name in ['httpx','fastapi','pydantic','python-dotenv','starlette']:
  try:versions[name]=version(name)
  except PackageNotFoundError:versions[name]='not installed'
 write(RESULTS/'runtime-environment.json',{'python':sys.version,'dependencies':versions,'recorded_at':now()})
 if (RESULTS/'plan.json').exists():
  plan=read(RESULTS/'plan.json')
  if plan['settings']!=settings or plan['freeze_sha256']!=digest(manifest):raise ValueError('Resume settings differ from the frozen batch.')
 else:
  write(RESULTS/'plan.json',{'created_at':now(),'settings':settings,'freeze_sha256':digest(manifest),'runner_revision':'e1-continue-on-validation-failure-v1','conversations':manifest['conversations'],'primary_calls_planned':89,'max_model_repair_calls':74,'tool_protocol':'Sequential per-turn ledger, one bounded model repair, deterministic cleanup and settlement closure. Invalid updates logged, last valid state retained, then next turn.','baseline_protocol':'One independent call per checkpoint, empty prior ledger, no model repair; failed checkpoints recorded explicitly.','source_attempts':'provenance/casino-350-original-attempts','human_labels_read':False,'final_review':False,'calibration_428_excluded':True})
 previous=read(RESULTS/'batch_status.json') if (RESULTS/'batch_status.json').exists() else {}
 status={'status':'running','model':MODEL,'started_at':now(),'human_labels_read':False,'scores_available':False,'conversations':previous.get('conversations',[])}
 def persist():write(RESULTS/'batch_status.json',status)
 persist()
 for cid in IDS:
  old=next((x for x in status['conversations'] if x['conversation_id']==cid),None)
  if usable_completed(old):print(cid+': already finished; no new calls.',flush=True);continue
  root=RESULTS/cid;root.mkdir(exist_ok=True)
  prior=sorted((root/'attempts').glob('*')) if (root/'attempts').exists() else []
  cache=committed_cache(prior[-1]/'output') if prior else []
  if not prior and cid == 'casino-350':
   cache=seed_calls(cid)
  attempt=root/'attempts'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');attempt.mkdir(parents=True)
  output=attempt/'output'
  def progress(journal):
   status['current']={'conversation_id':cid,'new_calls_this_attempt':journal.new_calls,'reused_calls':min(journal.index,len(cache))};persist()
  # Journal is placed in the existing parent; moved into output at exit.
  journal=JournalProvider(provider,attempt/'model_calls.jsonl',cache,progress)
  source=read(TASK/'inputs'/(cid+'.json'))
  print(f"{cid}: {len(source['utterances'])} turns; reusing {len(cache)} saved calls (including recorded failures).",flush=True)
  try:
   result=await compare(source,journal,output,single_call_baseline=True,continue_validation_failures=True)
   failures=read(output/'baseline_failures.json')
   ledger_failures=read(output/'ledger_failures.json')
   entry={'conversation_id':cid,'status':'completed_with_validation_failures' if failures or ledger_failures else 'completed','model':MODEL,'output_path':str(output),'ledger_checkpoints':len(result['ledger']),'baseline_checkpoints':len(result['baseline']),'baseline_failures':failures,'ledger_failures':ledger_failures,'new_calls':journal.new_calls,'cached_calls':min(journal.index,len(cache)),'completed_at':now()}
   status['conversations']=[x for x in status['conversations'] if x['conversation_id']!=cid]+[entry]
   print(f"{cid}: saved ledger {entry['ledger_checkpoints']}/3, baseline {entry['baseline_checkpoints']}/3.",flush=True)
   if ledger_failures or failures:print(f"  Recorded failures: {len(ledger_failures)} ledger updates, {len(failures)} baseline checkpoints.",flush=True)
  except Exception as exc:
   # No automatic API retry after a failed update. Same command explicitly
   # resumes this failed update later and preserves this attempt.
   status.update(status='blocked',failed_conversation=cid,error_type=type(exc).__name__,error='Request or runner failed; attempt saved. Resume reuses logged successes and validation failures without new calls.')
   persist();print(f'BLOCKED at {cid}: {type(exc).__name__}. Saved partial results; same command resumes.',flush=True)
   return 1
  finally:
   if (attempt/'model_calls.jsonl').exists() and output.exists():shutil.copy2(attempt/'model_calls.jsonl',output/'model_calls.jsonl')
   persist();package()
 status.pop('current',None)
 status['status']='completed' if all(x['status']=='completed' for x in status['conversations']) else 'completed_with_validation_failures'
 status['finished_at']=now();persist();archive=package()
 total_l=sum(x['ledger_checkpoints'] for x in status['conversations']);total_b=sum(x['baseline_checkpoints'] for x in status['conversations'])
 print(f"\n{status['status'].upper()}: ledger {total_l}/15, baseline {total_b}/15.",flush=True)
 print('Recorded ledger update failures: '+str(sum(len(x['ledger_failures']) for x in status['conversations'])),flush=True)
 print('Saved results: '+str(RESULTS));print('Send this ZIP back: '+str(archive))
 return 0 if status['status']=='completed' else 2

async def verify():
 check_freeze();provider,compare,metadata=boot()
 class Offline:
  mode='live';model=MODEL
  def __init__(self):self.calls=[]
  async def analyze(self,state):self.calls.append(copy.deepcopy(state));return {'points':[],'agreements':[]}
 import tempfile
 with tempfile.TemporaryDirectory(prefix='e1-offline-') as folder:
  for cid in IDS:
   source=read(TASK/'inputs'/(cid+'.json'));fake=Offline();result=await compare(source,fake,Path(folder)/cid,single_call_baseline=True,continue_validation_failures=True)
   n=len(source['utterances']);assert len(fake.calls)==n+3 and len(result['ledger'])==len(result['baseline'])==3
   expected=[(n+2)//3,(2*n+2)//3,n]
   for arm in ['ledger','baseline']:assert [p['through_utterance_id'] for p in result[arm]]==['u'+str(t) for t in expected]
   # Every request sees exactly a true prefix and never receives human labels.
   for request in fake.calls:
    prefix=request['utterances'];assert prefix==source['utterances'][:len(prefix)] and not request['overrides']
   print(cid+': offline prefix/checkpoint checks passed (no model calls).')
 print('Model forced to '+metadata(provider)['model']+'; frozen prompt and input hashes verified. No live model requests made.')

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--verify-only',action='store_true');parser.add_argument('--status',action='store_true');args=parser.parse_args()
 if args.status:
  print(json.dumps(read(RESULTS/'batch_status.json'),indent=2) if (RESULTS/'batch_status.json').exists() else 'Not started.');return 0
 if args.verify_only:asyncio.run(verify());return 0
 RESULTS.mkdir(exist_ok=True)
 original_lock=TASK.with_name('e1-gpt54mini')/'results/batch.lock'
 original_handle=original_lock.open('a+') if original_lock.parent.exists() else None
 if original_handle:
  try:fcntl.flock(original_handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:print('The original batch is running. No new calls made.');original_handle.close();return 1
 with (RESULTS/'batch.lock').open('a+') as lock:
  try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:print('This batch is already running. No new calls made.');return 1
  return asyncio.run(run_batch())
if __name__=='__main__':raise SystemExit(main())
