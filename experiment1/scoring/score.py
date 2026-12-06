"""Reproduce provisional semantic scores for both models, without API calls."""
from pathlib import Path
import copy,csv,hashlib,importlib.util,json,runpy

ROOT=Path(__file__).resolve().parent
IDS=['350','878','580','599','814']
MODELS=['gpt-4o-mini','gpt-5.4-mini']
PEOPLE=['Georgia','Gloria']
SCOPES=['shared_submitted','all_submitted','include_unsubmitted_draft_sensitivity']
def read(p):return json.loads(p.read_text())
def save(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,indent=2,ensure_ascii=False))
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
DECISIONS={MODELS[0]:module('d4o',ROOT/'gpt4o-match-decisions.py'),MODELS[1]:module('d54',ROOT/'gpt54mini-match-decisions.py')}
evaluate=runpy.run_path(str(ROOT/'scorer.py'))['evaluate']
labels={(p,c):read(ROOT/'labels'/f'{p}-casino-{c}-annotations.json') for p in PEOPLE for c in IDS}
common={c:set(g['checkpoint_id'] for g in labels['Georgia',c]['gold'])&set(g['checkpoint_id'] for g in labels['Gloria',c]['gold']) for c in IDS}
def pooled(rs):
 return {name:{'numerator':(n:=sum(r['overall'][name]['numerator'] for r in rs)),
               'denominator':(d:=sum(r['overall'][name]['denominator'] for r in rs)),
               'value':n/d if d else None} for name in rs[0]['overall']}
results=[];inputs=[];coverage=[]
for person in PEOPLE:
 for cid in IDS:
  label=labels[person,cid]
  coverage.append({'reference':person,'case':cid,'submitted':len(label['gold']),'complete':label['complete'],
                   'points':sum(len(g['points']) for g in label['gold']),
                   'agreements':sum(len(g['agreements']) for g in label['gold']),
                   'draft_present':label['workspace']['draft'] is not None})
for model in MODELS:
 decisions=DECISIONS[model]
 for cid in IDS:
  folder=ROOT/'predictions'/model/('casino-'+cid);meta=read(folder/'run.json');transcript=read(folder/'transcript.json')
  assert meta['model']==model and meta['prompt_version']=='ledger-v8'
  for person in PEOPLE:
   label=labels[person,cid]
   assert [(u['id'],u['speaker'],u['text']) for u in label['transcript']]==[(u['id'],u['speaker'],u['text']) for u in transcript]
   for arm in ['ledger','baseline']:
    ps=read(folder/(arm+'_predictions.json'));assert len(ps)==3
    for scope in SCOPES:
     gold=copy.deepcopy(label['gold'])
     if scope=='shared_submitted':gold=[g for g in gold if g['checkpoint_id'] in common[cid]]
     if scope=='include_unsubmitted_draft_sensitivity' and label['workspace']['draft']:
      draft=copy.deepcopy(label['workspace']['draft']);draft.update(checkpoint_id='turn-'+str(len(transcript)),through_utterance_id=transcript[-1]['id']);gold.append(draft)
     selected=[];matches=[]
     for g in gold:
      j=next(i for i,p in enumerate(ps) if p['checkpoint_id']==g['checkpoint_id']);p=ps[j];selected.append(copy.deepcopy(p))
      pairs=[]
      for gi,pi,valid in decisions.POINTS[person,cid,arm][j]:
       a,b=g['points'][gi-1],p['points'][pi-1];assert a['speaker']==b['speaker']
       pairs.append({'gold_id':a['id'],'prediction_id':b['id'],'response_link_valid':valid,'reviewer':'AI candidate matching; not human-approved'})
      deals=[{'gold_id':g['agreements'][gi-1]['id'],'prediction_id':p['agreements'][pi-1]['id']} for gi,pi in decisions.AGREEMENTS.get((person,cid,arm),[[],[],[]])[j]]
      matches.append({'checkpoint_id':g['checkpoint_id'],'reviewed':True,'reviewer_kind':'AI only; not human adjudication','points':pairs,'agreements':deals})
     data={'conversation_id':'casino-'+cid,'run_id':model+'/'+arm,'model':model,'arm':arm,
           'transcript':transcript,'gold':gold,'predictions':selected,'matches':matches,
           'reference_annotator':person,'scope':scope,'provisional':True,'human_approved':False,
           'matching_note':'reviewed means explicit AI inspection only; identity and statuses visible; raw original references remain unchanged'}
     result=evaluate(data);result.update(model=model,arm=arm,reference=person,scope=scope,provisional=True,human_approved=False)
     stem=f'{model}-{person}-{cid}-{arm}-{scope}';save(ROOT/'scoring-inputs'/(stem+'.json'),data);save(ROOT/'scores'/(stem+'.json'),result)
     inputs.append(data);results.append(result)
rows=[]
for scope in SCOPES:
 for model in MODELS:
  for person in PEOPLE:
   for arm in ['ledger','baseline']:
    rs=[r for r in results if (r['scope'],r['model'],r['reference'],r['arm'])==(scope,model,person,arm)]
    rows.append({'scope':scope,'model':model,'reference':person,'arm':arm,'checkpoints':sum(r['checkpoint_count'] for r in rs),'metrics':pooled(rs)})
summary={'provisional':True,'human_approved':False,'coverage':coverage,'rows':rows,
         'flags':{m:DECISIONS[m].FLAGS for m in MODELS},
         'limits':'Separate unreconciled original references; explicit unblinded AI candidate matches. Five correlated dialogues; no significance tests. Unequal model calls and repair. Continuation policy changed after a validation failure and is separately documented.'}
save(ROOT/'summary.json',summary)
with (ROOT/'scores.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['scope','model','reference','arm','checkpoints','metric','numerator','denominator','value'])
 for r in rows:
  for name,m in r['metrics'].items():w.writerow([r['scope'],r['model'],r['reference'],r['arm'],r['checkpoints'],name,m['numerator'],m['denominator'],m['value']])
with (ROOT/'checkpoint-scores.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['scope','model','reference','arm','conversation','checkpoint','metric','numerator','denominator','value'])
 for r in results:
  for c in r['checkpoints']:
   for name,m in c['metrics'].items():w.writerow([r['scope'],r['model'],r['reference'],r['arm'],r['conversation_id'],c['checkpoint_id'],name,m['numerator'],m['denominator'],m['value']])

# Explicit alternative mappings are applied independently to each original reference.
sensitivity=[]
for model in MODELS:
 d=DECISIONS[model]
 for person in PEOPLE:
  for arm in ['ledger','baseline']:
   altered=[];changes=[]
   for base in [x for x in inputs if x['model']==model and x['reference_annotator']==person and x['arm']==arm and x['scope']=='shared_submitted']:
    x=copy.deepcopy(base);cid=x['conversation_id'].split('-')[-1]
    alternatives=getattr(d,'SENSITIVITY_AGREEMENTS',{}).get((person,cid,arm),[[],[],[]])
    if model=='gpt-4o-mini' and cid=='599' and arm=='baseline':alternatives=[[],[],[(1,1)]]
    full=read(ROOT/'predictions'/model/('casino-'+cid)/(arm+'_predictions.json'))
    for g,p,m in zip(x['gold'],x['predictions'],x['matches']):
     j=next(i for i,q in enumerate(full) if q['checkpoint_id']==g['checkpoint_id'])
     for gi,pi in alternatives[j]:
      pair={'gold_id':g['agreements'][gi-1]['id'],'prediction_id':p['agreements'][pi-1]['id']}
      if pair not in m['agreements']:m['agreements'].append(pair);changes.append(cid+'/'+g['checkpoint_id'])
    altered.append(evaluate(x))
   sensitivity.append({'model':model,'reference':person,'arm':arm,'scope':'shared_submitted','changed_checkpoints':changes,
                       'metrics':pooled(altered),'note':'Specified local agreement sensitivities: evidence-resolved pronouns/recipient or partial-component credit. Not a confidence interval or exhaustive uncertainty bound.'})
save(ROOT/'agreement-sensitivities.json',sensitivity)

# Verify unchanged 4o decisions reproduce the earlier published provisional file.
old=ROOT/'prior-gpt4o-summary.json'
if old.exists():
 for r in read(old)['rows']:
  current=next(x for x in rows if (x['scope'],x['model'],x['reference'],x['arm'])==(r['scope'],'gpt-4o-mini',r['reference'],r['arm']))
  assert current['metrics']==r['metrics'],'Changed historical 4o score'
hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for folder in ['labels','predictions'] for p in sorted((ROOT/folder).rglob('*.json'))}
for name in ['scorer.py','score.py','build_report.py','gpt4o-match-decisions.py','gpt54mini-match-decisions.py']:hashes[name]=hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
save(ROOT/'source-hashes.json',hashes)
for r in rows:
 if r['scope']=='shared_submitted':print(r['model'],r['reference'],r['arm'],{k:f"{m['numerator']}/{m['denominator']}" for k,m in r['metrics'].items()})
