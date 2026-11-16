"""Ten simulated groups stress ordering and isolation; not an HUIT capacity claim."""
import asyncio
import httpx
from app.main import create_app
from test_audio_pipeline import wav
from test_backend import Fake


def test_ten_groups_five_chunks_each_have_no_cross_talk_or_duplicates(tmp_path):
    async def run():
        class Voices:
            active=0
            peak=0
            async def transcribe(self,kind,folder,path):
                index=int(path.stem.removeprefix('part'))
                self.active+=1;self.peak=max(self.peak,self.active)
                try:
                    # Deliberately different delays encourage out-of-order completions.
                    await asyncio.sleep(.003 if index%2==0 else .001)
                    return [dict(speaker=index%2,start=0,end=1,text=f'{folder.name}:{index}')]
                finally:self.active-=1
        voices=Voices();app=create_app(tmp_path,Fake(),voices)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as client:
                async def group(number):
                    names=[f'Group {number} A',f'Group {number} B']
                    sid=(await client.post('/api/sessions',json={'participants':names,'audio_pipeline':'local_huit'})).json()['id']
                    for i in range(2):
                        assert (await client.post(f'/api/sessions/{sid}/voices/{i}',files={'file':('voice.wav',wav(),'audio/wav')})).status_code==200
                    for i in range(5):
                        data=dict(segment_id=f'part{i}',start_ms=i*2000,end_ms=(i+1)*2000)
                        response=await client.post(f'/api/sessions/{sid}/audio/queue',data=data,files={'file':('audio.wav',wav(2),'audio/wav')})
                        assert response.status_code==202
                        # A repeated network response must not duplicate this audio.
                        if i==2:
                            assert (await client.post(f'/api/sessions/{sid}/audio/queue',data=data,files={'file':('audio.wav',wav(2),'audio/wav')})).status_code==202
                    return sid,names
                pairs=await asyncio.gather(*(group(i) for i in range(10)))
                await asyncio.wait_for(asyncio.gather(*(app.state.live_queue.workers[sid] for sid,_ in pairs)),5)
                for sid,names in pairs:
                    state=(await client.get('/api/sessions/'+sid)).json()
                    assert state['status']=='idle' and state['live_audio']['pending']==0
                    assert [u['id'] for u in state['utterances']]==['u1','u2','u3','u4','u5']
                    assert [u['text'] for u in state['utterances']]==[f'{sid}:{i}' for i in range(5)]
                    assert [u['speaker'] for u in state['utterances']]==[names[i%2] for i in range(5)]
                    assert len(state['audio_segments'])==len(state['points'])==5
                    assert state['processed_through']=='u5'
                assert voices.peak>1 # independent sessions really overlap
    asyncio.run(run())
