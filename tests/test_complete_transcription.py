import asyncio
import io
import wave
import pytest
from app.audio_pipeline import AudioPipelines, timed_turns
from app.main import create_app
from test_audio_pipeline import wav, Ledger
import httpx


def test_timed_transcription_preserves_words_across_recognition_gaps():
    words = [dict(start=0,end=1,text='First'),dict(start=1,end=2,text='speaker.'),
             dict(start=2,end=3,text='Uncertain'),dict(start=3,end=4,text='words.'),
             dict(start=4,end=5,text='Second speaker.')]
    windows = [dict(start=0,end=2,scores=[.9,.2]),dict(start=2,end=4,scores=[.3,.29]),
               dict(start=4,end=5,scores=[.1,.8])]
    turns=timed_turns(words,windows,5)
    assert [t['speaker'] for t in turns]==[0,None,1]
    assert ' '.join(t['text'] for t in turns)=='First speaker. Uncertain words. Second speaker.'


def test_zero_duration_word_is_not_silently_lost():
    words=[dict(start=0,end=1,text='Yes'),dict(start=1,end=1,text='indeed.')]
    assert timed_turns(words,[],2)[0]['text']=='Yes indeed.'


def test_untimed_transcript_keeps_text_without_inventing_identity():
    assert timed_turns([dict(start=0,end=None,text='Both people spoke.')],
        [dict(start=0,end=8,scores=[.9,.1])],8)==[
        dict(start=0,end=8,speaker=None,text='Both people spoke.')]


def test_full_original_audio_is_transcribed_concurrently_with_voice_recognition(tmp_path,monkeypatch):
    monkeypatch.setattr('app.audio_pipeline.readiness',lambda _:None)
    monkeypatch.setattr('app.audio_pipeline.recognition_problem',lambda:None)
    (tmp_path/'voices').mkdir()
    for i in range(2):(tmp_path/'voices'/f'{i}.wav').write_bytes(wav())
    path=tmp_path/'chunk.wav';original=wav(4);path.write_bytes(original)
    started=asyncio.Event()
    class Provider:
        async def transcribe_timed(self,clip):
            assert clip==path and clip.read_bytes()==original
            started.set()
            return [dict(start=0,end=4,text='All of the original speech.')]
    engine=AudioPipelines(Provider())
    def recognize(*args):
        import time
        for _ in range(100):
            if started.is_set():break
            time.sleep(.001)
        assert started.is_set(),'ASR should overlap recognition'
        raise ValueError('Unclear introduction')
    monkeypatch.setattr(engine,'_voice_windows',recognize)
    turns=asyncio.run(engine.transcribe('local_huit',tmp_path,path))
    assert turns==[dict(start=0,end=4,speaker=None,text='All of the original speech.')]
    assert path.read_bytes()==original


def test_unknown_voice_transcript_and_full_recording_survive_queue_failure(tmp_path):
    async def run():
        class Voices:
            fail=False
            async def transcribe(self,*args):
                if self.fail:raise ValueError('Recognition failed')
                return [dict(speaker=None,start=0,end=2,text='Do not lose these words.')]
        voices=Voices();app=create_app(tmp_path,Ledger(),voices)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://testserver') as client:
                sid=(await client.post('/api/sessions',json={'participants':['A','B'],'audio_pipeline':'local_huit'})).json()['id']
                for i in range(2):
                    r=await client.post(f'/api/sessions/{sid}/voices/{i}',files={'file':('voice.wav',wav(),'audio/wav')});assert r.status_code==200
                async def send(i):
                    r=await client.post(f'/api/sessions/{sid}/audio/queue',data=dict(segment_id=f'chunk{i}',start_ms=i*2000,end_ms=(i+1)*2000),files={'file':('chunk.wav',wav(2),'audio/wav')});assert r.status_code==202
                    await app.state.live_queue.workers[sid]
                await send(0)
                state=(await client.get('/api/sessions/'+sid)).json()
                assert state['utterances'][0]['speaker']=='Unknown speaker'
                assert state['status']=='idle' and state['points']==[]
                voices.fail=True;await send(1)
                response=await client.get(f'/api/sessions/{sid}/recording')
                assert response.status_code==200
                with wave.open(io.BytesIO(response.content)) as w: assert w.getnframes()/w.getframerate()==4
    asyncio.run(run())


def test_coarse_phrase_timestamp_can_begin_in_silence_without_losing_identity():
    words=[dict(start=0,end=3,text='Whole phrase.')]
    windows=[dict(start=0,end=2,scores=[.1,.09]),dict(start=1,end=3,scores=[.8,.2])]
    assert timed_turns(words,windows,3)[0]['speaker']==0


def test_phrase_covering_two_confident_voices_is_marked_uncertain():
    words=[dict(start=0,end=4,text='Both speakers in one ASR phrase.')]
    windows=[dict(start=0,end=2,scores=[.9,.1]),dict(start=2,end=4,scores=[.1,.9])]
    assert timed_turns(words,windows,4)[0]['speaker'] is None


def test_automatic_pipeline_retains_digital_silence_without_recognition_or_asr(tmp_path):
    path = tmp_path / 'silence.wav'
    out = io.BytesIO()
    with wave.open(out, 'wb') as writer:
        writer.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        writer.writeframes(b'\0\0' * 1296)
    path.write_bytes(out.getvalue())
    class NeverCalled:
        async def transcribe_timed(self, path):
            raise AssertionError('Silence should not reach ASR')
    engine = AudioPipelines(NeverCalled())
    assert asyncio.run(engine._transcribe_complete(tmp_path, path)) == []
    assert path.read_bytes() == out.getvalue()
