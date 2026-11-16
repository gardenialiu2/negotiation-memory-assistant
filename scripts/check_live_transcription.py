"""Exercise real Pyannote voice matching and HUIT transcription/ledger with prerecorded speech. Uses API quota."""
import argparse,asyncio,array,json,sys,time,io,wave
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
import httpx
from app.main import create_app
from app.audio_pipeline import AudioPipelines,read_wav,wav_bytes
from app.provider import Provider
from scripts.benchmark_live_audio import score
async def run(args):
 fixture=args.fixture;truth=json.loads((fixture/'fixture.json').read_text())
 provider=Provider();engine=AudioPipelines(provider)
 t=time.perf_counter();await engine.warmup();print(json.dumps({'event':'warmup','s':round(time.perf_counter()-t,2)}),flush=True)
 app=create_app(args.output/'sessions',provider,engine);names=['Test voice A','Test voice B']
 async with app.router.lifespan_context(app):
  async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',timeout=30) as client:
   r=await client.post('/api/sessions',json={'participants':names,'audio_pipeline':'local_huit'});r.raise_for_status();sid=r.json()['id']
   parts=[];offset=0
   for i in range(2):
    path=fixture/'voices'/f'{i}.wav';rate,pcm=read_wav(path)
    r=await client.post(f'/api/sessions/{sid}/voices/{i}',files={'file':('voice.wav',path.read_bytes(),'audio/wav')});r.raise_for_status()
    end=offset+round(len(pcm)/rate/2*1000);parts.append((offset,end,pcm,i));offset=end
   prefix=offset;rate,pcm=read_wav(fixture/'conversation.wav');samples=array.array('h',pcm)
   for frame in range(0,len(samples),rate*8):
    piece=pcm[frame*2:(frame+rate*8)*2];end=prefix+round((frame+len(piece)/2)/rate*1000);parts.append((offset,end,piece,None));offset=end
   start=time.perf_counter()
   for i,(at,end,piece,intro) in enumerate(parts):
    data={'segment_id':f'two-voices-{i}','start_ms':at,'end_ms':end}
    if intro is not None:data['intro_index']=intro
    r=await client.post(f'/api/sessions/{sid}/audio/queue',data=data,files={'file':('sample.wav',wav_bytes(rate,piece),'audio/wav')});r.raise_for_status()
   await asyncio.wait_for(app.state.live_queue.workers[sid],180)
   elapsed=time.perf_counter()-start;state=(await client.get(f'/api/sessions/{sid}')).json();turns=state['utterances'];conversation=[{**u,'start_ms':u['start_ms']-prefix,'end_ms':u['end_ms']-prefix} for u in turns if not u.get('is_introduction')]
   report={'session':sid,'status':state['status'],'error':state.get('last_error'),'wall_s':round(elapsed,2),'audio_s':offset/1000,'pending':state.get('live_audio',{}).get('pending'),'scores':score(samples,rate,truth['turns'],conversation,names),'turns':[{k:u.get(k) for k in ['speaker','text','start_ms','end_ms','is_introduction']} for u in turns]}
   (args.output/'report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report),flush=True)
   assert state['status']=='idle' and not state.get('live_audio',{}).get('pending'), report
   assert all(a['end_ms']<=b['start_ms'] for a,b in zip(turns,turns[1:])), report
   # One person rehearsing both slots must still get text rather than a blocked queue.
   r=await client.post('/api/sessions',json={'participants':names,'audio_pipeline':'local_huit'});r.raise_for_status();solo=r.json()['id']
   path=fixture/'voices'/'0.wav';rate,pcm=read_wav(path);duration=round(len(pcm)/rate/2*1000)
   for i in range(2):
    r=await client.post(f'/api/sessions/{solo}/voices/{i}',files={'file':('voice.wav',path.read_bytes(),'audio/wav')});r.raise_for_status()
   r=await client.post(f'/api/sessions/{solo}/audio/queue',data={'segment_id':'solo','start_ms':0,'end_ms':duration},files={'file':('solo.wav',path.read_bytes(),'audio/wav')});r.raise_for_status()
   await asyncio.wait_for(app.state.live_queue.workers[solo],60)
   state=(await client.get(f'/api/sessions/{solo}')).json()
   print(json.dumps({'event':'same_voice_fallback','status':state['status'],'turns':len(state['utterances']),'speakers':[u['speaker'] for u in state['utterances']],'text':' '.join(u['text'] for u in state['utterances'])}),flush=True)
   assert state['status']=='idle' and state['utterances'] and all(u['speaker']=='Unknown speaker' for u in state['utterances'])
   report['same_voice_fallback']={'status':state['status'],'speakers':[u['speaker'] for u in state['utterances']],'text_retained':True}
   (args.output/'report.json').write_text(json.dumps(report,indent=2))

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--fixture',type=Path,required=True)
 parser.add_argument('--output',type=Path,required=True)
 args=parser.parse_args()
 if args.output.exists():parser.error('Choose a new output directory.')
 args.output.mkdir(parents=True)
 asyncio.run(run(args))
