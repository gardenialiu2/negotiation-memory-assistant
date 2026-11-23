"""Voice -> LLM -> unknown regression checks. These do not claim live-model accuracy."""
import asyncio
import copy
import json
import pytest
import httpx
from fastapi.testclient import TestClient
from app.main import create_app
from app.speaker_fallback import apply_fallback, validate_fallback
from app.audio_pipeline import AudioPipelines, readiness
from test_audio_pipeline import wav, Ledger


def T(speaker,text='Words.',start=0,end=2):
    return dict(speaker=speaker,text=text,start=start,end=end)


def test_fallback_preserves_voice_anchors_words_and_timing_bounds():
    original=[T(0,'Can you deliver Friday?',0,1),T(None,'Monday instead. Yes, Monday works.',1,4),T(1,'Great.',4,5)]
    raw={'turns':[{'index':1,'speaker':'B','text':'Monday instead.'},{'index':1,'speaker':'A','text':'Yes, Monday works.'}]}
    output=validate_fallback(raw,original,['A','B'])
    assert output[0]==original[0] and output[-1]==original[-1]
    assert [t['speaker'] for t in output]==[0,1,0,1]
    assert output[1]['speaker_source']==output[2]['speaker_source']=='content_fallback'
    assert output[1]['start']==1 and output[1]['end']==output[2]['start'] and output[2]['end']==4
    assert output[1]['timing_source']=='estimated_from_text'
    assert ' '.join(t['text'] for t in output)==' '.join(t['text'] for t in original)


@pytest.mark.parametrize('entries',[
    [], # lost unknown span
    [{'index':0,'speaker':'B','text':'Can you deliver Friday?'}], # rewrote a voice anchor
    [{'index':1,'speaker':'C','text':'Not now.'}],
    [{'index':True,'speaker':'A','text':'Not now.'}],
    [{'index':1,'speaker':'A','text':'Now.'}], # dropped negation
    [{'index':1,'speaker':'A','text':'Notnow.'}], # changed word boundaries
    [{'index':1,'speaker':'A','text':'Not now. extra'}],
])
def test_invalid_fallback_never_changes_transcript(entries):
    original=[T(0,'Can you deliver Friday?',0,1),T(None,'Not now.',1,2)]
    with pytest.raises(ValueError):validate_fallback({'turns':entries},original,['A','B'])
    assert original[1]['speaker'] is None


def test_ambiguous_short_reply_can_abstain():
    result=validate_fallback({'turns':[dict(index=0,speaker=None,text='Okay.')]},[T(None,'Okay.')],['A','B'])
    assert result[0]['speaker'] is None and result[0]['text']=='Okay.'


class Guesser(Ledger):
    def __init__(self):self.calls=[];self.fail=False;self.mangle=False;self.contexts=[]
    async def guess_speakers(self,state,turns):
        self.calls.append(copy.deepcopy(turns));self.contexts.append(copy.deepcopy(state))
        if self.fail:raise ValueError('provider failed')
        return {'turns':[dict(index=i,speaker='B',text='changed' if self.mangle else t['text']) for i,t in enumerate(turns) if t['speaker'] is None]}


@pytest.mark.parametrize('mode',['off','voice','failure','invalid'])
def test_fallback_is_skipped_or_preserves_words_on_failure(mode,monkeypatch):
    g=Guesser();g.fail=mode=='failure';g.mangle=mode=='invalid'
    monkeypatch.setenv('SPEAKER_FALLBACK','off' if mode=='off' else 'auto')
    original=[T(0 if mode=='voice' else None)]
    result,event=asyncio.run(apply_fallback(g,{'participants':['A','B'],'utterances':[]},original))
    assert result==original
    if mode in ('off','voice'):assert g.calls==[] and event is None
    else:assert event['status']=='kept_unknown'


def test_missing_voice_dependencies_allow_configured_llm_fallback_only(monkeypatch):
    monkeypatch.setattr('app.audio_pipeline.importlib.util.find_spec',lambda _:None)
    for name in ('HUIT_API_KEY','HUIT_MODEL','HUIT_TRANSCRIPTION_MODEL'):monkeypatch.setenv(name,'test')
    monkeypatch.setenv('SPEAKER_FALLBACK','auto');assert readiness('local_huit') is None
    monkeypatch.setenv('SPEAKER_FALLBACK','off');assert 'requirements-diarization' in readiness('local_huit')


def test_missing_pyannote_still_transcribes_full_chunk(tmp_path,monkeypatch):
    monkeypatch.setattr('app.audio_pipeline.importlib.util.find_spec',lambda _:None)
    for name in ('HUIT_API_KEY','HUIT_MODEL','HUIT_TRANSCRIPTION_MODEL'):monkeypatch.setenv(name,'test')
    (tmp_path/'voices').mkdir()
    for i in range(2):(tmp_path/'voices'/f'{i}.wav').write_bytes(wav())
    p=tmp_path/'clip.wav';p.write_bytes(wav(2));before=p.read_bytes()
    class Provider:
        async def transcribe_timed(self,path):
            assert path.read_bytes()==before
            return [dict(start=0,end=2,text='Keep every word.')]
    result=asyncio.run(AudioPipelines(Provider()).transcribe('local_huit',tmp_path,p))
    assert result==[T(None,'Keep every word.')]
    assert p.read_bytes()==before


def test_synchronous_audio_fallback_skips_setup_and_survives_retry_and_replay(tmp_path):
    class VoiceEngine:
        async def transcribe(self,*args):return [T(None,'Monday instead.')]
    model=Guesser();app=create_app(tmp_path,model,VoiceEngine());client=TestClient(app)
    sid=client.post('/api/sessions',json={'participants':['A','B'],'audio_pipeline':'local_huit'}).json()['id']
    def send(name,start,index=None):
        data=dict(segment_id=name,start_ms=start,end_ms=start+2000)
        if index is not None:data['intro_index']=index
        return client.post(f'/api/sessions/{sid}/audio',data=data,files={'file':('clip.wav',wav(2),'audio/wav')}).json()
    assert send('intro',0,0)['utterances'][0]['is_introduction']
    assert model.calls==[]
    result=send('chunk',2000)
    assert result['utterances'][-1]['speaker']=='B'
    assert result['utterances'][-1]['speaker_source']=='content_fallback'
    assert all(not u.get('is_introduction') for u in model.contexts[-1]['utterances'])
    assert len(model.calls)==1
    client.post(f'/api/sessions/{sid}/retry');assert len(model.calls)==1
    assert send('chunk',2000)['utterances']==result['utterances'];assert len(model.calls)==1
    replay=client.post(f'/api/sessions/{sid}/replay',json={'mode':'audio'}).json()
    assert replay['status']=='idle' and replay['id']!=sid
    assert len(model.calls)==2 # fresh audio replay recomputes fallback
    assert client.get(f'/api/sessions/{sid}').json()['utterances']==result['utterances']


def test_live_fallback_uses_prior_applied_context_and_is_durable_across_ledger_retry(tmp_path):
    async def run():
        class Voices:
            async def transcribe(self,kind,folder,path):
                return [T(0 if path.stem=='first' else None,'Friday?' if path.stem=='first' else 'Monday instead.')]
        class Model(Guesser):
            ledger_fail=False
            async def analyze(self,state):
                if self.ledger_fail:raise ValueError('ledger failed')
                return await super().analyze(state)
        model=Model();app=create_app(tmp_path,model,Voices())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as client:
                sid=(await client.post('/api/sessions',json={'participants':['A','B'],'audio_pipeline':'local_huit'})).json()['id']
                for i in range(2):
                    await client.post(f'/api/sessions/{sid}/voices/{i}',files={'file':('voice.wav',wav(),'audio/wav')})
                async def send(name,start):
                    resp=await client.post(f'/api/sessions/{sid}/audio/queue',data=dict(segment_id=name,start_ms=start,end_ms=start+2000),files={'file':('x.wav',wav(2),'audio/wav')})
                    assert resp.status_code==202
                    await app.state.live_queue.workers[sid]
                await send('first',0);model.ledger_fail=True;await send('second',2000)
                assert len(model.calls)==1
                assert model.contexts[0]['utterances'][-1]['text']=='Friday?'
                model.ledger_fail=False;await client.post(f'/api/sessions/{sid}/retry')
                await app.state.live_queue.workers[sid]
                result=(await client.get(f'/api/sessions/{sid}')).json()
                assert result['status']=='idle' and len(result['utterances'])==2
                assert result['utterances'][-1]['speaker']=='B'
                assert len(model.calls)==1 # reuse saved labels after a downstream failure
                events=[json.loads(l) for l in (tmp_path/sid/'speaker_events.jsonl').read_text().splitlines()]
                assert sum(e.get('event')=='speaker_fallback' for e in events)==1
    asyncio.run(run())


def test_provider_speaker_request_includes_anchors_context_and_allows_abstaining(monkeypatch):
    from app.provider import Provider
    for name,value in [('APP_MODE','live'),('HUIT_MODEL','test-model'),('HUIT_API_KEY','test-only')]:monkeypatch.setenv(name,value)
    client_class=httpx.AsyncClient;seen=[]
    def handle(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200,json={'output':[{'content':[{'type':'output_text','text':'{"turns":[{"index":1,"speaker":null,"text":"Okay."}]}'}]}]})
    monkeypatch.setattr(httpx,'AsyncClient',lambda **kw:client_class(**kw,transport=httpx.MockTransport(handle)))
    state=dict(participants=['A','B'],context='Room cleaning.',utterances=[dict(id='u1',speaker='A',text='My name is A',is_introduction=True),dict(id='u2',speaker='B',text='What day?')])
    turns=[T(0,'Wednesday.',0,1),T(None,'Okay.',1,2)]
    out,event=asyncio.run(apply_fallback(Provider(),state,turns))
    assert out[0]==turns[0] and out[1]['speaker'] is None
    body=seen[0];payload=json.loads(body['input'].split('Data follows:\n',1)[1])
    assert payload['recent'][0]['text']=='What day?' and len(payload['recent'])==1
    assert payload['turns'][0]['speaker']==0
    assert payload['turns'][0]['index']==0 and payload['turns'][1]['index']==1
    assert payload['unknown_indices']==[1]
    assert 'use null' in body['instructions']
    assert event['prompt_version']=='speaker-fallback-v2'
