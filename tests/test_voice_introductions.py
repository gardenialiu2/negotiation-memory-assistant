"""Setup speech stays in recordings/transcripts but can never become ledger evidence."""
import asyncio
import copy
import io
import json
import wave
import zipfile

import httpx
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.transcript_import import parse_transcript
from test_audio_pipeline import wav
from test_backend import Fake


class CaptureLedger(Fake):
    def __init__(self):
        self.inputs=[]

    async def analyze(self,state):
        self.inputs.append(copy.deepcopy(state))
        return await super().analyze(state)


class IntroVoices:
    async def transcribe(self,kind,folder,path):
        if path.stem=='intro0':
            return [dict(speaker=0,start=0,end=5,text='My name is Alex and I am the buyer.')]
        if path.stem=='intro1':
            return [dict(speaker=1,start=0,end=5,text='My name is Jordan and I am the seller.')]
        return [dict(speaker=0,start=0,end=.9,text='Can you deliver 300 units for $500?'),
                dict(speaker=1,start=1,end=1.9,text='Yes, 300 units for $500.')]


def record(client,sid,name,start,duration,index=None):
    data=dict(segment_id=name,start_ms=start,end_ms=start+duration*1000)
    if index is not None:data['intro_index']=index
    response=client.post(f'/api/sessions/{sid}/audio',data=data,files={'file':('audio.wav',wav(duration),'audio/wav')})
    assert response.status_code==200,response.text
    return response.json()


@pytest.mark.parametrize('replay_mode',['transcript','audio'])
def test_recording_transcript_export_retry_and_replay_keep_setup_out_of_arguments(tmp_path,replay_mode):
    model=CaptureLedger();client=TestClient(create_app(tmp_path,model,IntroVoices()))
    sid=client.post('/api/sessions',json={'participants':['Alex','Jordan'],'audio_pipeline':'local_huit'}).json()['id']
    for i in range(2):
        assert client.post(f'/api/sessions/{sid}/voices/{i}',files={'file':('voice.wav',wav(),'audio/wav')}).status_code==200
    for i in range(2):
        state=record(client,sid,f'intro{i}',i*6000,6,i)
        assert record(client,sid,f'intro{i}',i*6000,6,i)['utterances']==state['utterances']
        assert model.inputs==[]
        assert state['status']=='idle' and state['processed_through']==f'u{i+1}'
        assert state['points']==state['agreements']==[]
    state=record(client,sid,'conversation',12000,2)
    assert [u.get('is_introduction',False) for u in state['utterances']]==[True,True,False,False]
    assert [u['id'] for u in model.inputs[-1]['utterances']]==['u3','u4']
    assert [p['evidence_ids'] for p in state['points']]==[['u3'],['u4']]
    with wave.open(io.BytesIO(client.get(f'/api/sessions/{sid}/recording').content),'rb') as recording:
        assert recording.getnframes()/recording.getframerate()==14 # includes both introductions
    with zipfile.ZipFile(io.BytesIO(client.get(f'/api/sessions/{sid}/export').content)) as archive:
        text=archive.read('transcript.txt').decode()
        imported=parse_transcript(text,['Alex','Jordan'])
        assert [u.get('is_introduction',False) for u in imported]==[True,True,False,False]
        assert 'My name is Alex' in text
    client.post(f'/api/sessions/{sid}/retry')
    replay=client.post(f'/api/sessions/{sid}/replay',json={'mode':replay_mode}).json()
    assert replay['status']=='idle'
    assert len(replay['utterances'])==4
    assert [u.get('is_introduction',False) for u in replay['utterances']]==[True,True,False,False]
    for payload in model.inputs:
        assert all(not u.get('is_introduction') for u in payload['utterances'])
        assert all('My name' not in u['text'] for u in payload['utterances'])


def test_queued_intro_flags_are_persisted_and_later_speech_cannot_be_hidden(tmp_path):
    async def run():
        model=CaptureLedger();app=create_app(tmp_path,model,IntroVoices())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as client:
                sid=(await client.post('/api/sessions',json={'participants':['Alex','Jordan'],'audio_pipeline':'local_huit'})).json()['id']
                for i in range(2):
                    await client.post(f'/api/sessions/{sid}/voices/{i}',files={'file':('voice.wav',wav(),'audio/wav')})
                async def post(name,start,duration,index=None):
                    data=dict(segment_id=name,start_ms=start,end_ms=start+duration*1000)
                    if index is not None:data['intro_index']=index
                    return await client.post(f'/api/sessions/{sid}/audio/queue',data=data,files={'file':('audio.wav',wav(duration),'audio/wav')})
                for i in range(2):
                    assert (await post(f'intro{i}',i*6000,6,i)).status_code==202
                    await asyncio.wait_for(app.state.live_queue.workers[sid],2)
                assert model.inputs==[]
                state=(await client.get('/api/sessions/'+sid)).json()
                assert len(state['utterances'])==2 and all(u['is_introduction'] for u in state['utterances'])
                assert state['live_audio']['pending']==0 and state['processed_through']=='u2'
                # Retrying the same upload with a different purpose must not change its classification.
                assert (await post('intro0',0,6)).status_code==409
                assert (await post('hidden-later',12000,2,0)).status_code==409
                assert (await post('conversation',12000,2)).status_code==202
                await asyncio.wait_for(app.state.live_queue.workers[sid],2)
                state=(await client.get('/api/sessions/'+sid)).json()
                assert state['processed_through']=='u4'
                assert [u['id'] for u in model.inputs[-1]['utterances']]==['u3','u4']
    asyncio.run(run())


def test_imported_setup_flags_survive_and_are_not_sent_to_ledger(tmp_path):
    model=CaptureLedger();client=TestClient(create_app(tmp_path,model))
    for content in [
        '[u1] Alex (0.0s) [voice introduction]: My name is Alex.',
        json.dumps({'utterances':[dict(speaker='Alex',text='My name is Alex.',is_introduction=True)]}),
    ]:
        sid=client.post('/api/sessions',json={'participants':['Alex','Jordan']}).json()['id']
        preview=client.post(f'/api/sessions/{sid}/transcript/preview',json={'content':content}).json()
        assert preview['utterances'][0]['is_introduction']
        state=client.post(f'/api/sessions/{sid}/transcript',json={'content':content}).json()
        assert state['status']=='idle' and state['processed_through']=='u1'
        assert state['points']==state['agreements']==[] and state['utterances'][0]['is_introduction']
    assert model.inputs==[]
    with pytest.raises(ValueError,match='true or false'):
        parse_transcript('[{"speaker":"Alex","text":"Hi","is_introduction":"false"}]',['Alex','Jordan'])


def test_a_model_cannot_use_setup_turns_as_argument_evidence(tmp_path):
    class BadEvidence(CaptureLedger):
        async def analyze(self,state):
            result=await super().analyze(state)
            result['points'][0]['evidence_ids']=['u1'] # excluded setup turn
            return result
    model=BadEvidence();client=TestClient(create_app(tmp_path,model))
    sid=client.post('/api/sessions',json={'participants':['Alex','Jordan']}).json()['id']
    content=json.dumps([dict(speaker='Alex',text='My name is Alex.',is_introduction=True),
                        dict(speaker='Alex',text='I need 300 units.')])
    state=client.post(f'/api/sessions/{sid}/transcript',json={'content':content}).json()
    assert state['status']=='error' and state['points']==[]
    assert all([u['id'] for u in payload['utterances']]==['u2'] for payload in model.inputs)
