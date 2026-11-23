"""Real async requests with deliberately reordered and blocked model completions."""
import asyncio
import copy
import json

import httpx
from app.main import create_app
from test_audio_pipeline import wav, Ledger


async def create_pair(client):
    state = (await client.post('/api/sessions', json={'participants':['Alex','Jordan'], 'audio_pipeline':'local_huit'})).json()
    sid = state['id']
    for i in range(2):
        assert (await client.post(f'/api/sessions/{sid}/voices/{i}', files={'file':('voice.wav',wav(),'audio/wav')})).status_code == 200
    return sid


async def upload(client, sid, number, **extra):
    fields = dict(start_ms=(number-1)*2000, end_ms=number*2000, segment_id=f'chunk{number}')
    fields.update(extra)
    return await client.post(f'/api/sessions/{sid}/audio/queue', data=fields,
                             files={'file':('audio.wav',wav(2),'audio/wav')})


async def finish(app, sid):
    await asyncio.wait_for(asyncio.shield(app.state.live_queue.workers[sid]), 3)


def test_upload_and_recognition_overlap_ledger_analysis_without_losing_order(tmp_path):
    async def run():
        analyzing = asyncio.Event(); release = asyncio.Event(); recognized_second = asyncio.Event()
        snapshots = []
        class Model(Ledger):
            async def analyze(self, state):
                snapshots.append(copy.deepcopy(state))
                if len(snapshots) == 1:
                    analyzing.set(); await release.wait()
                return {'points':[dict(id=f'p{i+1}', description=u['text'], speaker=u['speaker'],
                                       status='unaddressed', evidence_ids=[u['id']], response_ids=[],
                                       contests=[], needs_review=False) for i,u in enumerate(state['utterances'])],
                        'agreements':[]}
        class Voices:
            async def transcribe(self, kind, folder, path):
                if path.stem == 'chunk2': recognized_second.set()
                return [dict(speaker=0 if path.stem=='chunk1' else 1, start=0,end=1,text=path.stem)]
        app=create_app(tmp_path, Model(), Voices())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as client:
                sid=await create_pair(client)
                assert (await upload(client,sid,1)).status_code==202
                await asyncio.wait_for(analyzing.wait(),2)
                # The prior ledger call is still blocked: both the upload ACK and recognition must complete.
                assert (await asyncio.wait_for(upload(client,sid,2),1)).status_code==202
                await asyncio.wait_for(recognized_second.wait(),2)
                state=(await client.get('/api/sessions/'+sid)).json()
                assert [u['text'] for u in state['utterances']]==['chunk1']
                assert state['live_audio']['pending']==2
                release.set();await finish(app,sid)
                state=(await client.get('/api/sessions/'+sid)).json()
                assert [u['id'] for u in state['utterances']]==['u1','u2']
                assert [u['speaker'] for u in state['utterances']]==['Alex','Jordan']
                assert [u['text'] for u in snapshots[-1]['utterances']]==['chunk1','chunk2']
                assert state['processed_through']=='u2' and state['live_audio']['pending']==0
                assert state['status']=='idle'
                assert [p['id'] for p in snapshots[-1]['points']]==['p1']
                assert [p['id'] for p in state['points']]==['p1','p2']
    asyncio.run(run())


def test_later_recognition_can_finish_first_but_never_enter_transcript_first(tmp_path):
    async def run():
        first=asyncio.Event(); release=asyncio.Event(); second=asyncio.Event()
        class Voices:
            async def transcribe(self,kind,folder,path):
                if path.stem=='chunk1':first.set();await release.wait()
                else:second.set()
                return [dict(speaker=0,start=0,end=1,text=path.stem)]
        app=create_app(tmp_path,Ledger(),Voices())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as client:
                sid=await create_pair(client)
                assert (await upload(client,sid,2)).status_code==409 # missing first chunk
                await upload(client,sid,1);await asyncio.wait_for(first.wait(),2)
                await upload(client,sid,2)
                # Lookahead must notice a newly enqueued chunk even while chunk1 is blocked.
                await asyncio.wait_for(second.wait(),2)
                assert (await client.get('/api/sessions/'+sid)).json()['utterances']==[]
                release.set();await finish(app,sid)
                state=(await client.get('/api/sessions/'+sid)).json()
                assert [u['text'] for u in state['utterances']]==['chunk1','chunk2']
    asyncio.run(run())


def test_failures_stop_at_gap_and_retry_does_not_duplicate_audio_or_turns(tmp_path):
    async def run():
        class Model(Ledger):
            fail=True
            async def analyze(self,state):
                if self.fail:raise ValueError('Model unavailable')
                return await super().analyze(state)
        class Voices:
            calls=0
            async def transcribe(self,*args):
                self.calls+=1
                return [dict(speaker=1,start=0,end=1,text='Accepted')]
        model=Model();voices=Voices();app=create_app(tmp_path,model,voices)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as client:
                sid=await create_pair(client)
                await upload(client,sid,1);await finish(app,sid)
                state=(await client.get('/api/sessions/'+sid)).json()
                assert state['status']=='error' and len(state['utterances'])==1
                assert (await upload(client,sid,1)).status_code==202
                assert (await upload(client,sid,1,end_ms=3000)).status_code==409
                assert (await upload(client,sid,2,start_ms=1000)).status_code==409
                assert (await client.post(f'/api/sessions/{sid}/replay',json={'mode':'audio'})).status_code==409
                model.fail=False
                await client.post(f'/api/sessions/{sid}/retry');await finish(app,sid)
                state=(await client.get('/api/sessions/'+sid)).json()
                assert state['status']=='idle' and state['live_audio']['pending']==0
                assert len(state['utterances'])==len(state['audio_segments'])==1
                assert voices.calls==1 # cached recognition survives ledger failure
    asyncio.run(run())


def test_shutdown_and_restart_resume_saved_audio_without_repeating_recognition(tmp_path):
    async def run():
        entered=asyncio.Event()
        class SlowLedger(Ledger):
            async def analyze(self,state):
                entered.set();await asyncio.Event().wait()
        class Voices:
            calls=0
            async def transcribe(self,*args):
                self.calls+=1
                return [dict(speaker=0,start=0,end=1,text='Persisted')]
        voices=Voices();app=create_app(tmp_path,SlowLedger(),voices)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as client:
                sid=await create_pair(client);await upload(client,sid,1)
                await asyncio.wait_for(entered.wait(),2)
        restarted=create_app(tmp_path,Ledger(),voices)
        async with restarted.router.lifespan_context(restarted):
            await finish(restarted,sid)
            state=restarted.state.live_queue.view(restarted.state.store.read(sid))
            assert state['status']=='idle' and state['processed_through']=='u1'
            assert len(state['utterances'])==1 and voices.calls==1
    asyncio.run(run())


def test_failed_earlier_recognition_blocks_later_ready_turns_until_retry(tmp_path):
    async def run():
        release=asyncio.Event(); second=asyncio.Event()
        class Voices:
            fail=True
            calls=[]
            async def transcribe(self,kind,folder,path):
                self.calls.append(path.stem)
                if path.stem=='chunk1' and self.fail:
                    await release.wait();raise ValueError('Unclear voice')
                if path.stem=='chunk2':second.set()
                return [dict(speaker=0,start=0,end=1,text=path.stem)]
        voices=Voices();app=create_app(tmp_path,Ledger(),voices)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as client:
                sid=await create_pair(client)
                await upload(client,sid,1);await upload(client,sid,2)
                await asyncio.wait_for(second.wait(),2);release.set();await finish(app,sid)
                state=(await client.get('/api/sessions/'+sid)).json()
                assert state['status']=='error' and state['utterances']==[]
                voices.fail=False
                await client.post(f'/api/sessions/{sid}/retry');await finish(app,sid)
                state=(await client.get('/api/sessions/'+sid)).json()
                assert [u['text'] for u in state['utterances']]==['chunk1','chunk2']
                assert voices.calls.count('chunk1')==2 and voices.calls.count('chunk2')==1
    asyncio.run(run())


def test_retry_during_failed_worker_cleanup_is_honored(tmp_path):
    async def run():
        cancelling=asyncio.Event();finish_cleanup=asyncio.Event();later_started=asyncio.Event()
        class Model(Ledger):
            fail=True
            async def analyze(self,state):
                if self.fail:
                    await later_started.wait()
                    raise ValueError('Ledger unavailable')
                return await super().analyze(state)
        class Voices:
            block=True
            async def transcribe(self,kind,folder,path):
                if path.stem=='chunk2' and self.block:
                    later_started.set()
                    try:await asyncio.Event().wait()
                    finally:
                        cancelling.set();await finish_cleanup.wait()
                return [dict(speaker=0,start=0,end=1,text=path.stem)]
        model=Model();voices=Voices();app=create_app(tmp_path,model,voices)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as client:
                sid=await create_pair(client)
                await upload(client,sid,1);await upload(client,sid,2)
                await asyncio.wait_for(cancelling.wait(),2)
                old=app.state.live_queue.workers[sid]
                model.fail=False;voices.block=False
                await client.post(f'/api/sessions/{sid}/retry')
                finish_cleanup.set();await asyncio.wait_for(old,2);await asyncio.sleep(0)
                await finish(app,sid)
                state=(await client.get('/api/sessions/'+sid)).json()
                assert state['status']=='idle' and state['live_audio']['pending']==0
                assert [u['text'] for u in state['utterances']]==['chunk1','chunk2']
    asyncio.run(run())


def test_full_queue_backpressure_retries_same_chunk_without_loss(tmp_path):
    async def run():
        release = asyncio.Event()
        class Voices:
            async def transcribe(self, kind, folder, path):
                await release.wait()
                return [dict(speaker=0, start=0, end=1, text=path.stem)]
        app = create_app(tmp_path, Ledger(), Voices())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver') as client:
                sid = await create_pair(client)
                for i in range(1, 33):
                    assert (await upload(client, sid, i)).status_code == 202
                assert (await upload(client, sid, 33)).status_code == 429
                assert not (tmp_path/sid/'audio'/'chunk33.wav').exists()
                release.set()
                await finish(app, sid)
                assert (await upload(client, sid, 33)).status_code == 202
                await finish(app, sid)
                state = (await client.get('/api/sessions/'+sid)).json()
                assert [u['text'] for u in state['utterances']] == [f'chunk{i}' for i in range(1,34)]
                assert len(state['audio_segments']) == 33
                assert state['live_audio']['pending'] == 0
    asyncio.run(run())


def test_ready_transcripts_catch_up_before_redundant_ledger_calls(tmp_path):
    async def run():
        first = asyncio.Event(); second = asyncio.Event(); release = asyncio.Event()
        analyzed = []
        class Voices:
            async def transcribe(self, kind, folder, path):
                if path.stem == 'chunk1':
                    first.set(); await release.wait()
                elif path.stem == 'chunk2':
                    second.set()
                return [dict(speaker=0, start=0, end=1, text=path.stem)]
        class Model(Ledger):
            async def analyze(self, state):
                analyzed.append([u['text'] for u in state['utterances']])
                await asyncio.sleep(.001)
                return {'points': [], 'agreements': []}
        app = create_app(tmp_path, Model(), Voices())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://testserver') as client:
                sid = await create_pair(client)
                await upload(client, sid, 1); await first.wait()
                for i in range(2, 5):
                    await upload(client, sid, i)
                await second.wait(); release.set(); await finish(app, sid)
                state = (await client.get('/api/sessions/' + sid)).json()
                expected = [f'chunk{i}' for i in range(1, 5)]
                assert [u['text'] for u in state['utterances']] == expected
                assert analyzed[-1] == expected and len(analyzed) < len(expected)
                assert state['processed_through'] == 'u4' and state['status'] == 'idle'
                assert any(j.get('ledger_deferred') for j in app.state.live_queue.jobs(sid))
                assert state['live_audio']['pending'] == 0
    asyncio.run(run())
