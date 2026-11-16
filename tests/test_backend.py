import io
import json
import wave
import pytest
from fastapi.testclient import TestClient
from app.main import create_app, validate_prediction

class Fake:
    mode='demo'
    model='test'
    fail=False
    async def analyze(self,state):
        if self.fail: raise ValueError('Test failure')
        return {'points':[dict(id=f'p{i+1}',description=u['text'],speaker=u['speaker'],status='unaddressed',evidence_ids=[u['id']],response_ids=[],needs_review=False) for i,u in enumerate(state['utterances'])], 'agreements':[]}
    async def transcribe(self,path):
        if self.fail: raise ValueError('Test transcription failure')
        return 'Can delivery happen Friday?'

@pytest.fixture
def setup(tmp_path):
    fake=Fake()
    client=TestClient(create_app(tmp_path,fake))
    state=client.post('/api/sessions',json={'participants':['Alex','Jordan']}).json()
    return client,state['id'],fake,tmp_path

def add(client,sid,text='Friday?',speaker='Alex'):
    return client.post(f'/api/sessions/{sid}/utterances',json={'speaker':speaker,'text':text,'start_ms':0,'end_ms':1000})

def wav():
    stream=io.BytesIO()
    with wave.open(stream,'wb') as w:
        w.setparams((1,2,16000,0,'NONE','not compressed'))
        w.writeframes(b'\0\0'*160)
    return stream.getvalue()

def test_persistence_and_isolation(setup):
    client,sid,fake,path=setup
    result=add(client,sid).json()
    assert result['points'][0]['evidence_ids']==['u1']
    assert result['processed_through']=='u1'
    other=client.post('/api/sessions',json={'participants':['A','B']}).json()
    assert other['utterances']==[]
    restored=TestClient(create_app(path,fake)).get('/api/sessions/'+sid).json()
    assert restored['points']==result['points']
    assert (path/sid/'snapshots.jsonl').exists()

def test_failed_analysis_retry_preserves_input(setup):
    client,sid,fake,path=setup
    fake.fail=True
    state=add(client,sid).json()
    assert state['status']=='error' and len(state['utterances'])==1
    fake.fail=False
    state=client.post(f'/api/sessions/{sid}/retry').json()
    assert state['status']=='idle' and len(state['utterances'])==1
    assert len(state['points'])==1

def test_correction_survives_and_logs_original(setup):
    client,sid,fake,path=setup
    add(client,sid)
    corrected=client.post(f'/api/sessions/{sid}/corrections',json={'target_type':'point','target_id':'p1','changes':{'description':'Corrected'}}).json()
    assert corrected['points'][0]['description']=='Corrected'
    result=add(client,sid,'Price?').json()
    assert result['points'][0]['description']=='Corrected'
    assert result['points'][0]['needs_review']
    log=json.loads((path/sid/'corrections.jsonl').read_text())
    assert log['before']['description']=='Friday?'

def test_bad_refs_and_dropped_ids_rejected(setup):
    client,sid,_,_=setup
    state=add(client,sid).json()
    data={'points':state['points'],'agreements':[]}
    data['points'][0]['evidence_ids']=['missing']
    with pytest.raises(ValueError): validate_prediction(data,state)
    with pytest.raises(ValueError): validate_prediction({'points':[],'agreements':[]},state)

def test_audio_saved_on_failure_then_retry_and_idempotent(setup):
    client,sid,fake,path=setup
    fake.fail=True
    fields={'speaker':'Alex','start_ms':'0','end_ms':'100','segment_id':'seg1'}
    response=client.post(f'/api/sessions/{sid}/audio',data=fields,files={'file':('x.wav',wav(),'audio/wav')})
    assert response.status_code==200
    assert (path/sid/'audio'/'seg1.wav').exists()
    assert not response.json()['audio_segments'][0]['transcribed']
    fake.fail=False
    state=client.post(f'/api/sessions/{sid}/retry').json()
    assert len(state['utterances'])==1
    state=client.post(f'/api/sessions/{sid}/audio',data=fields,files={'file':('x.wav',wav(),'audio/wav')}).json()
    assert len(state['utterances'])==1

def test_replay_separate_original_and_export(setup):
    client,sid,_,_=setup
    add(client,sid)
    result=client.post(f'/api/sessions/{sid}/replay',json={'mode':'transcript'}).json()
    assert result['id']!=sid and result['source_session']==sid
    assert result['points'][0]['evidence_ids']==['u1']
    assert client.get(f'/api/sessions/{sid}/export').content.startswith(b'PK')

def test_invalid_speaker_and_correction(setup):
    client,sid,_,_=setup
    assert add(client,sid,speaker='Unknown').status_code==422
    add(client,sid)
    assert client.post(f'/api/sessions/{sid}/corrections',json={'target_type':'point','target_id':'p1','changes':{'id':'p2'}}).status_code==422
    assert client.get('/api/sessions/not-valid').status_code==404

def test_reject_remote_origin_and_host(setup):
    client,sid,_,_=setup
    assert client.post('/api/sessions',json={'participants':['A','B']},headers={'origin':'https://evil.example'}).status_code==403
    assert client.get('/api/config',headers={'host':'evil.example'}).status_code==400

def test_tunnel_audio_persistence_export_and_origin(tmp_path, monkeypatch):
    monkeypatch.setenv('ALLOWED_HOSTS', 'pilot-test.trycloudflare.com')
    root = tmp_path / 'tunnel-pilot'
    client = TestClient(create_app(root, Fake()), base_url='https://pilot-test.trycloudflare.com')
    headers = {'origin': 'https://pilot-test.trycloudflare.com'}
    created = client.post('/api/sessions', json={'participants':['Alex','Jordan']}, headers=headers)
    assert created.status_code == 200
    sid = created.json()['id']
    response = client.post(f'/api/sessions/{sid}/audio', headers=headers,
        data={'speaker':'Alex','start_ms':'0','end_ms':'10','segment_id':'remote1'},
        files={'file':('x.wav',wav(),'audio/wav')})
    assert response.status_code == 200 and response.json()['processed_through'] == 'u1'
    assert (root/sid/'audio'/'remote1.wav').read_bytes() == wav()
    restored = TestClient(create_app(root, Fake()), base_url='https://pilot-test.trycloudflare.com')
    assert len(restored.get(f'/api/sessions/{sid}').json()['utterances']) == 1
    assert restored.get(f'/api/sessions/{sid}/recording').content[:4] == b'RIFF'
    assert restored.get(f'/api/sessions/{sid}/export').content[:2] == b'PK'
    for origin in ['https://other.trycloudflare.com', 'http://pilot-test.trycloudflare.com', 'https://pilot-test.trycloudflare.com.evil.example']:
        assert client.post('/api/sessions', json={'participants':['A','B']}, headers={'origin':origin}).status_code == 403
    assert client.get('/api/config',headers={'host':'other.trycloudflare.com'}).status_code == 400

def test_tunnel_hosts_reject_wildcards(tmp_path, monkeypatch):
    monkeypatch.setenv('ALLOWED_HOSTS', '*.trycloudflare.com')
    with pytest.raises(ValueError, match='exact hostnames'):
        create_app(tmp_path, Fake())

def test_audio_combination_and_request_snapshot(setup):
    client,sid,_,path=setup
    for i in range(2):
        result=client.post(f'/api/sessions/{sid}/audio',data={'speaker':'Alex','start_ms':str(i*100),'end_ms':str((i+1)*100),'segment_id':f's{i}'},files={'file':('x.wav',wav(),'audio/wav')})
        assert result.status_code==200
    response=client.get(f'/api/sessions/{sid}/recording')
    with wave.open(io.BytesIO(response.content),'rb') as reader:
        assert reader.getnframes()==320
    first=json.loads((path/sid/'model_updates.jsonl').read_text().splitlines()[0])
    assert len(first['input']['utterances'])==1
    from app.provider import PROMPT_VERSION
    assert first['prompt_version']==PROMPT_VERSION

def test_failed_transcript_replay_resumes_full_queue_after_restart(setup):
    client,sid,fake,path=setup
    add(client,sid,'First')
    add(client,sid,'Second')
    add(client,sid,'Third')
    original=client.get(f'/api/sessions/{sid}').json()
    fake.fail=True
    failed=client.post(f'/api/sessions/{sid}/replay',json={'mode':'transcript'}).json()
    assert failed['status']=='error'
    assert len(failed['replay_queue'])==3
    assert len(failed['utterances'])==1
    fake.fail=False
    restarted=TestClient(create_app(path,fake))
    completed=restarted.post(f"/api/sessions/{failed['id']}/retry").json()
    assert [u['text'] for u in completed['utterances']]==['First','Second','Third']
    assert completed['replay_cursor']==3
    again=restarted.post(f"/api/sessions/{failed['id']}/retry").json()
    assert again['utterances']==completed['utterances']
    assert client.get(f'/api/sessions/{sid}').json()==original

def test_failed_audio_replay_retains_tail_and_resumes(setup):
    client,sid,fake,path=setup
    for i in range(3):
        client.post(f'/api/sessions/{sid}/audio',data={'speaker':'Alex','start_ms':str(i*100),'end_ms':str((i+1)*100),'segment_id':f's{i}'},files={'file':('x.wav',wav(),'audio/wav')})
    original=client.get(f'/api/sessions/{sid}').json()
    fake.fail=True
    failed=client.post(f'/api/sessions/{sid}/replay',json={'mode':'audio'}).json()
    assert len(failed['audio_segments'])==3 and len(failed['replay_queue'])==3
    assert len(list((path/failed['id']/'audio').glob('*.wav')))==3
    fake.fail=False
    completed=client.post(f"/api/sessions/{failed['id']}/retry").json()
    assert len(completed['utterances'])==3 and completed['replay_cursor']==3
    assert client.post(f"/api/sessions/{failed['id']}/retry").json()['utterances']==completed['utterances']
    assert client.get(f'/api/sessions/{sid}').json()==original

def test_failed_earlier_audio_blocks_later_transcription(setup):
    client,sid,fake,path=setup
    attempted=[]
    async def transcribe(path):
        attempted.append(path.name)
        if fake.fail: raise ValueError('Unavailable')
        return path.stem
    fake.transcribe=transcribe
    fake.fail=True
    for i in range(2):
        client.post(f'/api/sessions/{sid}/audio',data={'speaker':'Alex','start_ms':str(i*100),'end_ms':str((i+1)*100),'segment_id':f's{i}'},files={'file':('x.wav',wav(),'audio/wav')})
    assert attempted==['s0.wav','s0.wav']
    fake.fail=False
    completed=client.post(f'/api/sessions/{sid}/retry').json()
    assert [u['text'] for u in completed['utterances']]==['s0','s1']
    assert attempted[-2:]==['s0.wav','s1.wav']

def test_frontend_assets_resolve(setup):
    client,_,_,_=setup
    for filename in ('app.js','recorder-worklet.js'):
        response=client.get('/static/'+filename)
        assert response.status_code==200
        assert 'javascript' in response.headers['content-type']
    assert client.get('/static/style.css').status_code==200
    assert client.get('/').status_code==200


def test_invalid_model_evidence_gets_one_logged_repair(setup):
    client,sid,fake,path=setup
    calls=[]
    original=fake.analyze
    async def malformed_then_fixed(state):
        calls.append(state)
        out=await original(state)
        if len(calls)==1: out['points'][0]['status']='addressed'
        return out
    fake.analyze=malformed_then_fixed
    result=add(client,sid).json()
    assert result['status']=='idle'
    assert len(calls)==2 and 'validation_feedback' in calls[1]
    assert result['points'][0]['status']=='unaddressed'
    logs=[json.loads(s) for s in (path/sid/'model_updates.jsonl').read_text().splitlines()]
    assert logs[0]['valid'] is False and logs[0]['repair_pending']
    assert logs[1]['valid'] is True


def test_unsupported_closure_stays_open_after_bounded_repair(setup):
    client,sid,fake,path=setup
    calls=[]
    original=fake.analyze
    async def always_bad(state):
        calls.append(state)
        out=await original(state)
        out['points'][0]['status']='addressed'
        return out
    fake.analyze=always_bad
    result=add(client,sid).json()
    assert len(calls)==2 and result['status']=='idle'
    assert len(result['utterances'])==1
    assert result['points'][0]['status']=='unaddressed'
    assert result['points'][0]['needs_review'] is True
    logged=json.loads((path/sid/'model_updates.jsonl').read_text().splitlines()[-1])
    assert logged['valid'] is False and logged['applied_valid'] is True
    assert logged['output']['points'][0]['status']=='addressed'
    assert logged['applied_output']['points'][0]['status']=='unaddressed'


def test_empty_transcription_does_not_block_next_turn_or_audio_replay(setup):
    client,sid,fake,path=setup
    async def transcribe(path):
        return '' if path.name=='silent.wav' else 'Can delivery happen Friday?'
    fake.transcribe=transcribe
    for i,name in enumerate(['silent','speech']):
        result=client.post(f'/api/sessions/{sid}/audio',data={'speaker':'Alex','start_ms':i*100,'end_ms':(i+1)*100,'segment_id':name},files={'file':('x.wav',wav(),'audio/wav')}).json()
        assert result['status']=='idle'
    assert len(result['utterances'])==1
    assert result['audio_segments'][0]['no_speech']
    assert (path/sid/'audio'/'silent.wav').exists()
    replay=client.post(f'/api/sessions/{sid}/replay',json={'mode':'audio'}).json()
    assert replay['status']=='idle' and replay['replay_cursor']==2
    assert len(replay['utterances'])==1


def test_one_sided_proposal_cannot_be_current_agreement(setup):
    client,sid,_,_=setup
    state=add(client,sid,'Three firewood for me. Is that a deal?').json()
    agreement={'id':'a1','terms':'Three firewood','evidence_ids':['u1'],'status':'current','needs_review':False}
    with pytest.raises(ValueError,match='both participants'):
        validate_prediction({'points':state['points'],'agreements':[agreement]},state)
    state=add(client,sid,'Yes, agreed.',speaker='Jordan').json()
    agreement['evidence_ids']=['u1','u2']
    assert validate_prediction({'points':state['points'],'agreements':[agreement]},state)['agreements']


def three_turns(client,sid):
    add(client,sid,'Delivery Friday?')
    add(client,sid,'Monday instead.',speaker='Jordan')
    return add(client,sid,'And the price?').json()


def test_link_fields_default_empty_and_old_sessions_load(setup):
    client,sid,_,_=setup
    from app.main import Point, Agreement
    assert Point.model_validate({'id':'p1','description':'Friday','speaker':'Alex','status':'unaddressed','evidence_ids':['u1']}).contests==[]
    assert Agreement.model_validate({'id':'a1','terms':'Monday','evidence_ids':['u1','u2'],'status':'current'}).point_ids==[]
    state=three_turns(client,sid)
    assert all(p['contests']==[] for p in state['points'])
    # A session saved before ledger-v5 has no link fields at all.
    store=client.app.state.store
    saved=store.read(sid)
    for p in saved['points']: p.pop('contests')
    saved['agreements']=[{'id':'a1','terms':'Monday delivery','evidence_ids':['u1','u2'],'status':'current','needs_review':False}]
    store.save(saved)
    assert 'contests' not in client.get(f'/api/sessions/{sid}').json()['points'][0]
    corrected=client.post(f'/api/sessions/{sid}/corrections',json={'target_type':'agreement','target_id':'a1','changes':{'terms':'Monday'}})
    assert corrected.status_code==200
    old=client.get(f'/api/sessions/{sid}').json()
    assert validate_prediction({'points':old['points'],'agreements':old['agreements']},old)['agreements'][0]['point_ids']==[]


def test_valid_links_pass_validation(setup):
    client,sid,_,_=setup
    state=three_turns(client,sid)
    points=state['points']
    points[1]['contests']=['p1']
    agreement={'id':'a1','terms':'Monday delivery','evidence_ids':['u1','u2'],'status':'current','point_ids':['p1','p2'],'needs_review':False}
    output=validate_prediction({'points':points,'agreements':[agreement]},state)
    assert output['points'][1]['contests']==['p1']
    assert output['agreements'][0]['point_ids']==['p1','p2']


@pytest.mark.parametrize('point,contests,point_ids,message',[
    (0,['p1'],[],'p1 cannot contest itself'),
    (1,['p9'],[],'p2 contests unknown point p9'),
    (2,['p1'],[],'p3 contests p1, a point by the same speaker'),
    (1,[],['p1','p9'],'a1 settles unknown point p9'),
])
def test_invalid_links_rejected(setup,point,contests,point_ids,message):
    client,sid,_,_=setup
    state=three_turns(client,sid)
    points=state['points']
    points[point]['contests']=contests
    agreement={'id':'a1','terms':'Monday delivery','evidence_ids':['u1','u2'],'status':'current','point_ids':point_ids,'needs_review':False}
    with pytest.raises(ValueError,match=message):
        validate_prediction({'points':points,'agreements':[agreement]},state)


def test_bad_links_are_dropped_after_bounded_repair(setup):
    client,sid,fake,path=setup
    calls=[]
    original=fake.analyze
    async def bad_links(state):
        calls.append(state)
        out=await original(state)
        if len(out['points'])==2:
            out['points'][1]['contests']=['p2','p1','p9']
            out['agreements']=[{'id':'a1','terms':'Monday','evidence_ids':['u1','u2'],'status':'current','point_ids':['p1','p9'],'needs_review':False}]
        return out
    fake.analyze=bad_links
    add(client,sid)
    result=add(client,sid,'Monday instead.',speaker='Jordan').json()
    assert len(calls)==3 and 'cannot contest itself' in calls[2]['validation_feedback']['error']
    assert result['status']=='idle' and result['last_error'] is None
    assert result['points'][1]['contests']==['p1']
    # p2 has no later opposite-speaker response. A link alone cannot invent acceptance.
    assert result['agreements'][0]['point_ids']==['p1']
    assert result['points'][1]['needs_review']
    assert result['points'][1]['status']=='unaddressed'
    logged=json.loads((path/sid/'model_updates.jsonl').read_text().splitlines()[-1])
    assert logged['valid'] is False and logged['applied_valid'] is True
    assert logged['output']['points'][1]['contests']==['p2','p1','p9']


def test_prompt_version_and_link_instructions(setup):
    client,_,_,_=setup
    from app.provider import PROMPT, PROMPT_VERSION
    assert PROMPT_VERSION=='ledger-v8'
    assert client.get('/api/config').json()['prompt_version']=='ledger-v8'
    for phrase in ('contests lists the IDs of points raised by the OTHER participant','point_ids lists the IDs of the points an agreement settles',
                   'Never attribute it to whoever raised it','A question asking whether a proposed deal is acceptable is NOT acceptance'):
        assert phrase in PROMPT


def test_demo_provider_output_has_empty_links_and_validates(monkeypatch):
    monkeypatch.setenv('APP_MODE','demo')
    import asyncio
    from app.provider import Provider
    provider=Provider()
    assert provider.mode=='demo'
    state={'participants':['Alex','Jordan'],'context':'','utterances':[{'id':'u1','speaker':'Alex','text':'Friday?'},{'id':'u2','speaker':'Jordan','text':'Monday.'}],
           'points':[{'id':'p1','description':'Friday?','speaker':'Alex','status':'unaddressed','evidence_ids':['u1'],'response_ids':[],'needs_review':True}],
           'agreements':[{'id':'a1','terms':'Monday','evidence_ids':['u1','u2'],'status':'current','needs_review':False}]}
    raw=asyncio.run(provider.analyze(state))
    assert [p['contests'] for p in raw['points']]==[[],[]]
    assert raw['agreements'][0]['point_ids']==[]
    assert validate_prediction(raw,state)['points'][1]['speaker']=='Jordan'


def test_legacy_api_stays_manual_when_browser_default_is_automatic(tmp_path, monkeypatch):
    monkeypatch.setenv('AUDIO_PIPELINE', 'local_huit')
    client = TestClient(create_app(tmp_path, Fake()))
    assert client.get('/api/config').json()['default_audio_pipeline'] == 'local_huit'
    sid = client.post('/api/sessions', json={'participants':['A','B']}).json()['id']
    result = client.post(f'/api/sessions/{sid}/audio',
        data={'speaker':'A','start_ms':0,'end_ms':10,'segment_id':'legacy'},
        files={'file':('x.wav',wav(),'audio/wav')}).json()
    assert result['audio_pipeline'] == 'manual'
    assert result['status'] == 'idle' and len(result['utterances']) == 1

def test_agreement_closes_every_competing_position():
    from app.main import close_settled
    P=lambda i,ev,rs,c,st='partially_addressed':dict(id=i,description=i,speaker='A',status=st,evidence_ids=ev,response_ids=rs,contests=c,needs_review=False)
    ledger={'points':[P('p1',['u1'],['u2'],[]),P('p2',['u2'],['u3'],['p1']),P('p3',['u3'],[],['p2'],'unaddressed'),P('p4',['u1'],[],[],'unaddressed')],
            'agreements':[dict(id='a1',terms='t',evidence_ids=['u3','u4'],status='current',point_ids=['p3'],needs_review=False)]}
    ledger['points'][1]['speaker']='B'
    close_settled(ledger,[{'id':f'u{i}','speaker':'A' if i%2 else 'B'} for i in range(1,5)])
    assert ledger['agreements'][0]['point_ids']==['p1','p2','p3']
    assert [p['status'] for p in ledger['points']]==['addressed','addressed','addressed','unaddressed']
    assert ledger['points'][2]['response_ids']==['u4'] and ledger['points'][3]['response_ids']==[]


def test_transcription_drops_invented_phrases_and_keeps_speech():
    from app.provider import spoken_text
    seg=lambda t,nsp,lp:{'text':t,'no_speech_prob':nsp,'avg_logprob':lp}
    assert spoken_text({'text':'Thank you.','segments':[seg(' Thank you.',.47,-.87)]})==''
    assert spoken_text({'text':'x','segments':[seg(' Yep, the 12th works.',.04,-.25),seg(' Thanks for watching!',.2,-.9)]})=='Yep, the 12th works.'
    assert spoken_text({'text':'Thank you.','segments':[seg(' Thank you.',.02,-.2)]})=='Thank you.'
    assert spoken_text({'text':' plain json '})=='plain json'


def test_turn_split_never_changes_words():
    from app.provider import check_turns
    P=['A (buyer)','B (seller)'];text='When do you need it? By the 11th.'
    good={'turns':[{'why':'q','speaker':P[1],'text':'When do you need it?'},{'speaker':P[0],'text':'By the 11th.'}]}
    assert [t['speaker'] for t in check_turns(good,text,P)]==[P[1],P[0]]
    assert check_turns({'turns':[{'speaker':P[1],'text':'When do you need it?'},{'speaker':P[0],'text':'By the 12th.'}]},text,P) is None
    assert check_turns({'turns':[{'speaker':'C','text':text}]},text,P) is None
    assert check_turns({'turns':[{'speaker':P[0],'text':'When do you need it?'},{'speaker':P[0],'text':'By the 11th.'}]},text,P)==[{'speaker':P[0],'text':text}]
    assert check_turns({'nope':1},text,P) is None


def test_audio_segment_is_split_into_turns_by_content(setup):
    client,_,provider,path=setup
    sid=client.post('/api/sessions',json={'participants':['A','B']}).json()['id']
    async def transcribe(p,hint=''): return 'When do you need it? By the 11th.'
    async def split_turns(state,text,button): return [{'speaker':'B','text':'When do you need it?'},{'speaker':'A','text':'By the 11th.'}]
    provider.transcribe=transcribe;provider.split_turns=split_turns
    import io,wave
    buf=io.BytesIO()
    with wave.open(buf,'wb') as w: w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b'\0\0'*80)
    state=client.post(f'/api/sessions/{sid}/audio',files={'file':('s.wav',buf.getvalue(),'audio/wav')},data={'speaker':'A','start_ms':0,'end_ms':10000,'segment_id':'seg1'}).json()
    turns=state['utterances']
    assert [(u['speaker'],u['text']) for u in turns]==[('B','When do you need it?'),('A','By the 11th.')]
    assert turns[0]['start_ms']==0 and turns[0]['end_ms']==turns[1]['start_ms'] and turns[1]['end_ms']==10000
    assert all(u['speaker_source']=='content' and u['audio_file']=='seg1.wav' for u in turns)


def test_page_link_previews_use_the_requesting_address(tmp_path):
    client=TestClient(create_app(tmp_path,Fake()))
    page=client.get('/',headers={'x-forwarded-proto':'https'})
    assert page.status_code==200 and '{{ORIGIN}}' not in page.text
    assert '<meta property="og:image" content="https://testserver/static/og.png">' in page.text
    assert page.headers['cache-control']=='no-cache'
    for asset in ('og.png','favicon.svg','favicon-32.png','apple-touch-icon.png'):
        assert client.get('/static/'+asset).status_code==200
