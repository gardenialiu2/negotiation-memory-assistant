"""Measure real speaker recognition under concurrent sessions, without HUIT charges.

Uses annotated public speech, the real Pyannote model and real queue endpoints.
Transcription and ledger providers are stubs: this measures recognition capacity,
ordering, persistence and upload acknowledgements, not HUIT/classroom end-to-end
latency. No microphone is captured and no audio leaves the machine.
"""
import argparse
import array
import asyncio
import json
import math
import os
from pathlib import Path
import sys
import time
from datetime import datetime

# Support invocation as a standalone script from the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from dotenv import load_dotenv
from app.audio_pipeline import AudioPipelines, read_wav, wav_bytes
from app.main import create_app


class BenchmarkProvider:
    mode = 'demo'
    model = 'benchmark-stub-no-external-calls'

    async def transcribe(self, path, hint=''):
        return 'Benchmark speech; transcription is stubbed.'

    async def analyze(self, state):
        return {'points': [], 'agreements': []}


def score(samples, rate, truth, utterances, names):
    results=[]
    for turn in truth:
        voiced=correct=0
        for offset in range(round(turn['start']*rate),round(turn['end']*rate),max(1,rate//50)):
            frame=samples[offset:offset+rate//50]
            if not frame or sum(x*x for x in frame)/len(frame)<(32768*.005)**2:
                continue
            voiced+=1
            midpoint=(offset+len(frame)/2)/rate*1000
            if any(u['speaker']==names[turn['speaker']] and u['start_ms']<=midpoint<u['end_ms'] for u in utterances):
                correct+=1
        results.append(correct/voiced if voiced else None)
    return results


def percentile(values, fraction):
    return sorted(values)[max(0,math.ceil(len(values)*fraction)-1)] if values else None


async def benchmark(args):
    load_dotenv()
    os.environ['PYANNOTE_DEVICE']=args.device
    os.environ['HF_HUB_OFFLINE']='1'
    os.environ['TRANSFORMERS_OFFLINE']='1'
    import torch
    devices=dict(cuda=torch.cuda.is_available(),mps=torch.backends.mps.is_available())
    if args.device in devices and not devices[args.device]:
        raise SystemExit(f'{args.device} is unavailable in this runtime; no GPU performance result can be produced.')
    if args.output.exists():
        raise SystemExit('Output exists; choose a new output directory.')
    args.output.mkdir(parents=True)
    fixture=json.loads((args.fixture/'fixture.json').read_text())
    if fixture.get('synthetic') or not fixture.get('assembled'):
        raise SystemExit('Use the documented assembled public-speech fixture.')
    rate,pcm=read_wav(args.fixture/'conversation.wav')
    audio_s=len(pcm)/(rate*2)
    samples=array.array('h',pcm)
    if sys.byteorder!='little':samples.byteswap()
    provider=BenchmarkProvider();engine=AudioPipelines(provider)
    preload=time.perf_counter();await engine.warmup();preload_s=time.perf_counter()-preload
    print(json.dumps(dict(event='model_ready',device=engine.device,preload_s=round(preload_s,3))),flush=True)
    app=create_app(args.output/'sessions',provider,engine)
    acknowledgements=[];identities=[];started=time.perf_counter()
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver',timeout=30) as client:
            async def send_group(number):
                names=[f'Load group {number} A',f'Load group {number} B']
                response=await client.post('/api/sessions',json={'participants':names,'audio_pipeline':'local_huit'})
                response.raise_for_status();sid=response.json()['id'];identities.append((sid,names))
                for i in range(2):
                    response=await client.post(f'/api/sessions/{sid}/voices/{i}',files={'file':('reference.wav',(args.fixture/'voices'/f'{i}.wav').read_bytes(),'audio/wav')})
                    response.raise_for_status()
                chunk_frames=round(args.chunk_seconds*rate)
                for index,offset in enumerate(range(0,len(samples),chunk_frames)):
                    end=min(len(samples),offset+chunk_frames)
                    if args.realtime:await asyncio.sleep((end-offset)/rate)
                    sent=time.perf_counter()
                    response=await client.post(f'/api/sessions/{sid}/audio/queue',
                        data={'segment_id':f'part{index}','start_ms':round(offset/rate*1000),'end_ms':round(end/rate*1000)},
                        files={'file':('chunk.wav',wav_bytes(rate,pcm[offset*2:end*2]),'audio/wav')})
                    response.raise_for_status();acknowledgements.append(time.perf_counter()-sent)
                print(json.dumps(dict(event='group_uploaded',group=number,elapsed_s=round(time.perf_counter()-started,3))),flush=True)
            await asyncio.gather(*(send_group(n) for n in range(args.groups)))
            # Keep emitting progress while the real, bounded CPU model drains the queue.
            while any(not app.state.live_queue.workers[sid].done() for sid,_ in identities):
                await asyncio.sleep(10)
                print(json.dumps(dict(event='processing',pending=sum(len(app.state.live_queue.pending(sid)) for sid,_ in identities),elapsed_s=round(time.perf_counter()-started,3))),flush=True)
            elapsed=time.perf_counter()-started
            groups=[]
            for sid,names in identities:
                state=app.state.live_queue.view(app.state.store.read(sid))
                turns=state['utterances'];jobs=app.state.live_queue.jobs(sid)
                scores=score(samples,rate,fixture['turns'],turns,names)
                ordered=all(a['end_ms']<=b['start_ms'] for a,b in zip(turns,turns[1:]))
                groups.append(dict(session_id=sid,status=state['status'],pending=state['live_audio']['pending'],
                    turn_count=len(turns),chronological=ordered,
                    unique_turn_ids=len({u['id'] for u in turns})==len(turns),
                    processed_through=state['processed_through'],last_turn=turns[-1]['id'] if turns else None,
                    per_turn_correct_voiced_frame_fraction=scores,
                    job_total_latencies_s=[round((datetime.fromisoformat(j['finished_at'])-datetime.fromisoformat(j['received_at'])).total_seconds(),3) for j in jobs if 'finished_at' in j],
                    errors=[j.get('error') for j in jobs if j.get('error')]))
    report=dict(scope=__doc__,device=engine.device,available_devices=devices,groups=args.groups,
                upload_mode='capture-paced' if args.realtime else 'burst',chunk_seconds=args.chunk_seconds,
                model_preload_s=round(preload_s,3),audio_seconds_per_group=audio_s,processing_wall_s=round(elapsed,3),
                aggregate_audio_seconds_per_wall_second=round(args.groups*audio_s/elapsed,3),
                upload_ack_p50_s=round(percentile(acknowledgements,.5),3),upload_ack_p95_s=round(percentile(acknowledgements,.95),3),
                source_fixture=fixture,results=groups,
                limitations=['Local in-process HTTP transport, not Cloudflare or real network latency.',
                             'Public assembled speech, not live microphones or classroom noise.',
                             'HUIT transcription and ledger calls are stubbed; no HUIT load was tested.',
                             'No result establishes GPU performance unless device is cuda or mps.'])
    (args.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(event='finished',report=str(args.output/'report.json'),wall_s=round(elapsed,3))),flush=True)
    if any(g['status']!='idle' or g['pending'] or not g['chronological'] or not g['unique_turn_ids'] or g['processed_through']!=g['last_turn']
           or any(score is None or score < .75 for score in g['per_turn_correct_voiced_frame_fraction']) for g in groups):
        raise SystemExit('Load test failed; see report for errors.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--groups',type=int,default=2,choices=range(1,11))
    parser.add_argument('--chunk-seconds',type=int,default=8,choices=range(3,23))
    parser.add_argument('--device',choices=['auto','cpu','cuda','mps'],default='auto')
    parser.add_argument('--realtime',action='store_true',help='Pace uploads by audio duration instead of submitting a burst.')
    asyncio.run(benchmark(parser.parse_args()))


if __name__=='__main__':main()
