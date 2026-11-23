"""Resolution regressions: evidence ordering, issue closure, and complete-conversation review.

Fixtures are synthetic. Provider fakes verify system mechanics, not semantic LLM accuracy.
"""
import copy
import json
import pytest
from fastapi.testclient import TestClient
from app.main import create_app, validate_prediction, close_settled
from test_backend import Fake


def turn(i, speaker, text='proposal'):
    return dict(id=f'u{i}', speaker=speaker, text=text, start_ms=i*1000, end_ms=(i+1)*1000)


def point(i, speaker, ev, rs=(), issue='schedule', outcome='pending', status=None, contests=()):
    return dict(id=f'p{i}', description='Cleaning schedule', speaker=speaker,
                evidence_ids=list(ev), response_ids=list(rs), issue_id=issue, outcome=outcome,
                status=status or ('addressed' if outcome!='pending' else 'partially_addressed' if rs else 'unaddressed'),
                contests=list(contests), needs_review=False)


def state(turns, points=(), agreements=()):
    return dict(participants=['A','B'], utterances=turns, points=list(points), agreements=list(agreements))


@pytest.mark.parametrize('response',['u1','u2','u4'])
def test_response_must_be_later_and_from_other_participant(response):
    # u1 predates the proposal, u2 is the proposal, and u4 is the owner's repetition.
    s=state([turn(1,'B'),turn(2,'A'),turn(3,'B'),turn(4,'A')])
    p=point(1,'A',['u2'],[response])
    with pytest.raises(ValueError,match='other participant after'):
        validate_prediction(dict(points=[p],agreements=[]),s)
    p['response_ids']=['u3']
    assert validate_prediction(dict(points=[p],agreements=[]),s)['points'][0]['response_ids']==['u3']


def test_rejection_closes_proposal_without_creating_agreement():
    s=state([turn(1,'A','Can I just clean Wednesday?'),turn(2,'B','No, that does not work.')])
    output=validate_prediction(dict(points=[point(1,'A',['u1'],['u2'],outcome='rejected')],agreements=[]),s)
    assert output['points'][0]['status']=='addressed'
    assert output['agreements']==[]


def test_settlement_retires_same_speaker_alternatives_but_not_other_conditions_or_later_challenge():
    turns=[turn(1,'A','Wednesday only?'),turn(2,'B','No.'),turn(3,'A','We could both clean.'),
           turn(4,'B','You clean Wednesday and Saturday instead.'),turn(5,'A','Yes, I will.'),
           turn(6,'B','Actually Saturday is no longer possible.')]
    points=[point(1,'A',['u1'],['u2'],outcome='rejected'),
            point(2,'A',['u3'],['u4']),
            point(3,'B',['u4'],['u5'],outcome='accepted'),
            point(4,'A',['u3'],issue='snack'),
            point(5,'B',['u6'])]
    agreement=dict(id='a1',terms='A cleans Wednesday and Saturday',evidence_ids=['u4','u5'],
                   status='current',point_ids=['p3'],needs_review=False)
    out=validate_prediction(dict(points=points,agreements=[agreement]),state(turns))
    close_settled(out,turns)
    out=validate_prediction(out,state(turns))
    assert out['agreements'][0]['point_ids']==['p1','p2','p3']
    assert [p['outcome'] for p in out['points']]==['rejected','superseded','accepted','pending','pending']
    assert out['points'][1]['response_ids']==['u4'] # opposite speaker's proposal, not owner's acceptance
    assert out['points'][3]['status']==out['points'][4]['status']=='unaddressed'


def test_uncertain_agreement_never_automatically_closes_linked_points():
    turns=[turn(1,'A'),turn(2,'B')]
    p=point(1,'A',['u1'])
    a=dict(id='a1',terms='Unclear package',evidence_ids=['u1','u2'],status='current',point_ids=['p1'],needs_review=True)
    out=dict(points=[p],agreements=[a]);close_settled(out,turns)
    assert p['status']=='unaddressed'


class Inspect(Fake):
    def __init__(self): self.inputs=[]
    async def analyze(self,s):
        self.inputs.append(copy.deepcopy(s))
        return await super().analyze(s)


def test_unknown_turns_remain_context_without_becoming_evidence_and_setup_stays_excluded(tmp_path):
    model=Inspect();app=create_app(tmp_path,model);client=TestClient(app)
    sid=client.post('/api/sessions',json={'participants':['A','B']}).json()['id']
    s=app.state.store.read(sid)
    s['utterances']=[{**turn(1,'A','My name is A'),'is_introduction':True},turn(2,'A','I can clean'),
                     turn(3,'Unknown speaker','on Wednesday. Wednesday is too late.'),turn(4,'B','We need it earlier.')]
    app.state.store.save(s)
    result=client.post(f'/api/sessions/{sid}/review').json()
    assert result['status']=='idle'
    assert [u['id'] for u in model.inputs[-1]['utterances']]==['u2','u4']
    assert [u['id'] for u in model.inputs[-1]['context_utterances']]==['u2','u3','u4']
    bad=copy.deepcopy(result['points']);bad[0]['response_ids']=['u3'];bad[0]['status']='addressed'
    with pytest.raises(ValueError,match='unknown transcript evidence'):
        validate_prediction(dict(points=bad,agreements=[]),model.inputs[-1])


def test_final_review_waits_for_audio_is_idempotent_and_rechecks_after_correction(tmp_path):
    model=Inspect();app=create_app(tmp_path,model);client=TestClient(app)
    sid=client.post('/api/sessions',json={'participants':['A','B']}).json()['id']
    client.post(f'/api/sessions/{sid}/utterances',json={'speaker':'A','text':'Wednesday?'})
    s=app.state.store.read(sid);s['audio_segments']=[dict(transcribed=False)];app.state.store.save(s)
    assert client.post(f'/api/sessions/{sid}/review').status_code==409
    s['audio_segments']=[];app.state.store.save(s)
    out=client.post(f'/api/sessions/{sid}/review').json()
    assert model.inputs[-1]['final_review'] is True
    assert out['reviewed_through']=='u1'
    n=len(model.inputs)
    assert client.post(f'/api/sessions/{sid}/review').json()==out
    assert len(model.inputs)==n
    client.post(f'/api/sessions/{sid}/corrections',json={'target_type':'utterance','target_id':'u1','changes':{'text':'Saturday?'}})
    client.post(f'/api/sessions/{sid}/review')
    assert len(model.inputs)==n+2
    assert model.inputs[-1]['utterances'][0]['text']=='Saturday?'


def test_review_repairs_invalid_old_reply_citations_and_keeps_manual_overrides(tmp_path):
    class Repair(Inspect):
        async def analyze(self,s):
            self.inputs.append(copy.deepcopy(s))
            p=point(1,'A',['u2'],['u3'],outcome='rejected')
            if not s.get('validation_feedback'):p['response_ids']=['u1']
            return dict(points=[p],agreements=[])
    model=Repair();app=create_app(tmp_path,model);client=TestClient(app)
    sid=client.post('/api/sessions',json={'participants':['A','B']}).json()['id']
    s=app.state.store.read(sid);s.update(utterances=[turn(1,'B'),turn(2,'A'),turn(3,'B','No.')],
        overrides={'p1':{'description':'Manually corrected description'}})
    app.state.store.save(s)
    result=client.post(f'/api/sessions/{sid}/review').json()
    assert result['status']=='idle'
    assert len(model.inputs)==2 and 'after the point' in model.inputs[-1]['validation_feedback']['error']
    assert result['points'][0]['response_ids']==['u3']
    assert result['points'][0]['description']=='Manually corrected description'
    assert result['points'][0]['needs_review']


def test_later_revision_and_different_issue_contest_do_not_get_closed_by_old_agreement():
    turns=[turn(1,'A'),turn(2,'B'),turn(3,'A')]
    points=[point(1,'A',['u1','u3']),point(2,'A',['u1'],issue='snack',contests=['p3']),
            point(3,'A',['u1'])]
    a=dict(id='a1',terms='schedule only',evidence_ids=['u1','u2'],status='current',point_ids=['p3'])
    out=dict(points=points,agreements=[a]);close_settled(out,turns)
    assert out['agreements'][0]['point_ids']==['p3']
    assert points[0]['status']==points[1]['status']=='unaddressed'


def test_provider_sends_complete_context_and_final_review_flag(monkeypatch):
    import asyncio
    import httpx
    from app.provider import Provider
    monkeypatch.setenv('APP_MODE','live')
    monkeypatch.setenv('HUIT_MODEL','test-model')
    monkeypatch.setenv('HUIT_API_KEY','test-only')
    client_class=httpx.AsyncClient
    seen=[]
    def handle(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200,json={'status':'completed','output':[{'content':[{'type':'output_text','text':'{"points":[],"agreements":[]}'}]}]})
    monkeypatch.setattr(httpx,'AsyncClient',lambda **kwargs:client_class(**kwargs,transport=httpx.MockTransport(handle)))
    data=dict(context='',participants=['A','B'],utterances=[turn(1,'A')],points=[],agreements=[],
              context_utterances=[turn(1,'A'),turn(2,'Unknown speaker','Not Tuesday, Wednesday.')],final_review=True)
    asyncio.run(Provider().analyze(data))
    payload=json.loads(seen[0]['input'].split('Conversation data follows:\n',1)[1])
    assert payload['context_utterances'][1]['text']=='Not Tuesday, Wednesday.'
    assert payload['final_review'] is True
    assert len(payload['utterances'])==1


@pytest.mark.parametrize('reply', ['u1', 'u3', 'missing'])
def test_bounded_recovery_removes_invalid_replies_without_inventing_evidence(reply):
    from app.main import recover_response_citations
    s = state([turn(1, 'B'), turn(2, 'A'), turn(3, 'A'), turn(4, 'B')])
    raw = dict(points=[point(1, 'A', ['u2'], [reply], outcome='accepted')], agreements=[])
    recovered = recover_response_citations(raw, s)
    out = validate_prediction(recovered, s)['points'][0]
    assert out['response_ids'] == []
    assert out['status'] == 'unaddressed' and out['outcome'] == 'pending' and out['needs_review']
    assert raw['points'][0]['response_ids'] == [reply]


def test_recorded_live_failure_recovers_through_normal_analysis(tmp_path):
    # Exact structural mistake observed in the live 5-turn HUIT smoke test.
    class RepeatedBadReply(Fake):
        calls = 0
        async def analyze(self, s):
            self.calls += 1
            return dict(points=[dict(id='p1', description='300 units Friday for $500',
                speaker='A', status='addressed', evidence_ids=['u1', 'u3', 'u4'],
                response_ids=['u5'], contests=[], needs_review=False,
                issue_id='delivery_terms', outcome='accepted')], agreements=[dict(
                id='a1', terms='300 units Friday for $500', evidence_ids=['u4', 'u5'],
                status='current', point_ids=['p1'], needs_review=False)])
    fake = RepeatedBadReply()
    client = TestClient(create_app(tmp_path, fake))
    sid = client.post('/api/sessions', json={'participants':['A','B']}).json()['id']
    content = 'A: Can you deliver 300 units Friday for $500?\nB: No. Monday for $550.\nA: Can you do Friday for $500?\nB: Yes, 300 units Friday for $500.\nA: Yes, I agree.'
    result = client.post(f'/api/sessions/{sid}/transcript', json={'content':content})
    assert result.status_code == 200, result.text
    result = client.get(f'/api/sessions/{sid}').json()
    assert fake.calls == 2
    assert result['status'] == 'idle', result.get('last_error')
    assert result['points'][0]['response_ids'] == ['u4']
    assert result['points'][0]['needs_review']
    events = [json.loads(line) for line in (tmp_path/sid/'model_updates.jsonl').read_text().splitlines()]
    assert events[-1]['output']['points'][0]['response_ids'] == ['u5']
    assert events[-1]['applied_output']['points'][0]['response_ids'] == ['u4']
    assert events[-1]['applied_valid'] and not events[-1]['valid']


def test_recovery_keeps_valid_replies_and_rejects_bad_origin_evidence():
    from app.main import recover_response_citations
    s = state([turn(1, 'A'), turn(2, 'B'), turn(3, 'A')])
    raw = dict(points=[point(1, 'A', ['u1'], ['u2', 'u3'], outcome='rejected')], agreements=[])
    out = validate_prediction(recover_response_citations(raw, s), s)
    assert out['points'][0]['response_ids'] == ['u2']
    assert out['points'][0]['outcome'] == 'rejected'
    raw['points'][0]['evidence_ids'] = ['missing']
    with pytest.raises(ValueError, match='unknown transcript evidence'):
        validate_prediction(recover_response_citations(raw, s), s)


@pytest.mark.parametrize('refs', [['u1'], ['u1', 'u3']])
def test_unknown_voice_cannot_supply_the_other_participants_agreement(refs):
    s = state([turn(1, 'A'), turn(2, 'B'), turn(3, 'Unknown speaker')])
    a = dict(id='a1', terms='Monday', evidence_ids=refs, status='current', point_ids=['p1'])
    raw = dict(points=[point(1, 'A', ['u1'], ['u2'], outcome='accepted')], agreements=[a])
    with pytest.raises(ValueError, match='both participants'):
        validate_prediction(raw, s)
    from app.main import recover_response_citations
    out = validate_prediction(recover_response_citations(raw, s), s)
    assert out['agreements'] == []
    assert out['points'][0]['status'] == 'unaddressed'
    assert out['points'][0]['outcome'] == 'pending' and out['points'][0]['needs_review']
    assert raw['agreements'] == [a] and raw['points'][0]['outcome'] == 'accepted'


def test_bad_agreement_revision_preserves_existing_history_for_review():
    from app.main import recover_response_citations
    original = dict(id='a1', terms='Monday', evidence_ids=['u1', 'u2'], status='current', point_ids=['p1'])
    s = state([turn(1, 'A'), turn(2, 'B')], agreements=[original])
    raw = dict(points=[point(1, 'A', ['u1'])], agreements=[dict(original, terms='Friday', evidence_ids=['u1'])])
    out = validate_prediction(recover_response_citations(raw, s), s)
    assert out['agreements'][0]['terms'] == 'Monday'
    assert out['agreements'][0]['evidence_ids'] == ['u1', 'u2']
    assert out['agreements'][0]['needs_review'] and out['points'][0]['needs_review']


def test_unknown_agreement_evidence_remains_a_strict_error():
    from app.main import recover_response_citations
    s = state([turn(1, 'A'), turn(2, 'B')])
    raw = dict(points=[], agreements=[dict(id='a1', terms='Monday', evidence_ids=['missing'], status='current')])
    with pytest.raises(ValueError, match='unknown transcript evidence'):
        validate_prediction(recover_response_citations(raw, s), s)


def test_repeated_unsupported_agreement_does_not_block_saved_transcript(tmp_path):
    class UnsupportedAgreement(Fake):
        calls = 0
        async def analyze(self, s):
            self.calls += 1
            return dict(points=[point(1, 'A', ['u1'], ['u2'], outcome='accepted')], agreements=[
                dict(id='a1', terms='Monday', evidence_ids=['u1'], status='current', point_ids=['p1'])])
    fake = UnsupportedAgreement()
    client = TestClient(create_app(tmp_path, fake))
    sid = client.post('/api/sessions', json={'participants':['A','B']}).json()['id']
    client.post(f'/api/sessions/{sid}/transcript', json={'content':'A: Monday?\nB: Let me think.'}).raise_for_status()
    out = client.get(f'/api/sessions/{sid}').json()
    assert fake.calls == 2 and out['status'] == 'idle'
    assert len(out['utterances']) == 2 and out['processed_through'] == 'u2'
    assert out['agreements'] == [] and out['points'][0]['needs_review']
    assert out['points'][0]['status'] == 'unaddressed'
    events = [json.loads(line) for line in (tmp_path/sid/'model_updates.jsonl').read_text().splitlines()]
    assert events[-1]['output']['agreements'][0]['id'] == 'a1'
    assert events[-1]['applied_output']['agreements'] == []
    assert events[-1]['applied_valid'] and not events[-1]['valid']
