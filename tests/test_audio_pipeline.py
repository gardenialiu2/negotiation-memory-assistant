import asyncio
import io
import wave

import pytest
from fastapi.testclient import TestClient

from app.audio_pipeline import AudioPipelines, anchor_speakers, current_spans, reference_audio
from app.main import create_app


def wav(seconds=6, rate=16000):
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        w.writeframes(b'\x01\x00' * int(seconds * rate))
    return out.getvalue()


class Ledger:
    mode = 'demo'
    model = 'test'

    async def analyze(self, state):
        return {'points': [], 'agreements': []}


class Voices:
    def __init__(self):
        self.calls = []
        self.fail = False

    async def transcribe(self, kind, folder, path):
        self.calls.append((kind, folder.name, path.name))
        if self.fail:
            raise ValueError('Cannot distinguish voices')
        return [{'speaker': 1, 'start': 0.1, 'end': 0.9, 'text': 'A counteroffer.'},
                {'speaker': 0, 'start': 1, 'end': 1.9, 'text': 'I accept.'}]


def test_reference_labels_can_swap_without_swapping_people():
    durations = [6, 6, 3]
    spans = [{'speaker': 'B', 'start': 0, 'end': 6},
             {'speaker': 'A', 'start': 6, 'end': 12},
             {'speaker': 'A', 'start': 12.5, 'end': 14}]
    assert anchor_speakers(spans, durations) == {'B': 0, 'A': 1}
    assert current_spans(spans, durations, 12) == [{'speaker': 1, 'start': 0.5, 'end': 2}]


def test_indistinguishable_voices_fail_instead_of_guessing():
    with pytest.raises(ValueError, match='distinguish'):
        anchor_speakers([{'speaker': 'A', 'start': 0, 'end': 12}], [6, 6, 2])
    with pytest.raises(ValueError, match='no detected speech'):
        anchor_speakers([], [6, 6, 2])


def test_reference_audio_rejects_changed_microphone_rate(tmp_path):
    (tmp_path/'voices').mkdir()
    for i in range(2):
        (tmp_path/'voices'/f'{i}.wav').write_bytes(wav())
    path = tmp_path/'chunk.wav'
    path.write_bytes(wav(rate=48000))
    with pytest.raises(ValueError, match='sample rate changed'):
        reference_audio(tmp_path, path)


def test_automatic_turns_isolated_persisted_and_replayable(tmp_path):
    engine = Voices()
    app = create_app(tmp_path, Ledger(), engine)
    client = TestClient(app)
    sids = []
    for names in (['Alex', 'Jordan'], ['Sam', 'Taylor']):
        state = client.post('/api/sessions', json={'participants': names, 'audio_pipeline': 'local_huit'}).json()
        sid = state['id']; sids.append(sid)
        for i in range(2):
            result = client.post(f'/api/sessions/{sid}/voices/{i}', files={'file': ('voice.wav', wav(), 'audio/wav')})
            assert result.status_code == 200
        assert result.json()['voices_ready']
        fields = {'start_ms': 1000, 'end_ms': 3000, 'segment_id': 'same-id'}
        result = client.post(f'/api/sessions/{sid}/audio', data=fields, files={'file': ('chunk.wav', wav(2), 'audio/wav')})
        assert result.status_code == 200
        state = result.json()
        assert state['status'] == 'idle'
        assert [u['speaker'] for u in state['utterances']] == [names[1], names[0]]
        assert [u['start_ms'] for u in state['utterances']] == [1100, 2000]
        assert len(client.post(f'/api/sessions/{sid}/audio', data=fields, files={'file': ('chunk.wav', wav(2), 'audio/wav')}).json()['utterances']) == 2
        assert client.post(f'/api/sessions/{sid}/voices/0', files={'file': ('voice.wav', wav(), 'audio/wav')}).status_code == 409
    assert len(engine.calls) == 2 and engine.calls[0][1] != engine.calls[1][1]
    restored = TestClient(create_app(tmp_path, Ledger(), engine))
    assert len(restored.get(f'/api/sessions/{sids[0]}').json()['utterances']) == 2
    replay = restored.post(f'/api/sessions/{sids[0]}/replay', json={'mode': 'audio'}).json()
    assert replay['status'] == 'idle'
    assert len(replay['utterances']) == 2
    assert replay['processed_through'] == 'u2'
    assert (tmp_path/replay['id']/'voices'/'0.wav').exists()


def test_failed_diarization_keeps_audio_and_retry_has_no_duplicate_turns(tmp_path):
    engine = Voices(); engine.fail = True
    client = TestClient(create_app(tmp_path, Ledger(), engine))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B'], 'audio_pipeline': 'local_huit'}).json()['id']
    fields = {'start_ms': 0, 'end_ms': 2000, 'segment_id': 'test'}
    state = client.post(f'/api/sessions/{sid}/audio', data=fields, files={'file': ('chunk.wav', wav(2), 'audio/wav')}).json()
    assert state['status'] == 'error' and state['utterances'] == []
    assert (tmp_path/sid/'audio'/'test.wav').exists()
    engine.fail = False
    state = client.post(f'/api/sessions/{sid}/retry').json()
    assert len(state['utterances']) == 2
    assert client.post(f'/api/sessions/{sid}/retry').json()['utterances'] == state['utterances']


def test_local_pipeline_crops_current_audio_before_huit(tmp_path, monkeypatch):
    monkeypatch.setattr('app.audio_pipeline.readiness', lambda kind: None)
    (tmp_path/'voices').mkdir()
    for i in range(2): (tmp_path/'voices'/f'{i}.wav').write_bytes(wav())
    path = tmp_path/'chunk.wav'; path.write_bytes(wav(2))
    class Transcriber(Ledger):
        async def transcribe(self, clip):
            with wave.open(str(clip), 'rb') as reader:
                assert reader.getnframes() == 16000
            return 'Only current speech.'
    engine = AudioPipelines(Transcriber())
    monkeypatch.setattr(engine, '_local_spans', lambda rate, pcm: [
        dict(speaker='a', start=0, end=6), dict(speaker='b', start=6, end=12),
        dict(speaker='b', start=12, end=13)])
    turns = asyncio.run(engine.transcribe('local_huit', tmp_path, path))
    assert turns == [dict(speaker=1, start=0, end=1, text='Only current speech.')]


def test_voice_references_reject_silence_short_audio_and_unknown_participant(tmp_path):
    client = TestClient(create_app(tmp_path, Ledger(), Voices()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B'], 'audio_pipeline': 'local_huit'}).json()['id']
    route = f'/api/sessions/{sid}/voices'
    assert client.post(route+'/2', files={'file': ('x.wav', wav(), 'audio/wav')}).status_code == 422
    assert client.post(route+'/0', files={'file': ('x.wav', wav(1), 'audio/wav')}).status_code == 422
    silent = wav().replace(b'\x01\x00' * (6*16000), b'\x00\x00' * (6*16000))
    response = client.post(route+'/0', files={'file': ('x.wav', silent, 'audio/wav')})
    assert response.status_code == 422 and 'silent' in response.json()['detail']
    assert not (tmp_path/sid/'voices'/'0.wav').exists()


def test_invalid_engine_output_does_not_partially_append_turns(tmp_path):
    class Invalid(Voices):
        async def transcribe(self, *args):
            return [dict(speaker=0, start=0, end=1, text='Valid'),
                    dict(speaker=5, start=1, end=2, text='Unknown')]
    client = TestClient(create_app(tmp_path, Ledger(), Invalid()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B'], 'audio_pipeline': 'local_huit'}).json()['id']
    result = client.post(f'/api/sessions/{sid}/audio', data={'start_ms': 0, 'end_ms': 2000, 'segment_id': 'bad'},
                         files={'file': ('x.wav', wav(2), 'audio/wav')}).json()
    assert result['status'] == 'error' and result['utterances'] == []
    assert 'resolved_turns' not in result['audio_segments'][0]


def test_prefix_crossing_and_end_boundary_do_not_leak_reference_audio():
    spans = [dict(speaker='a', start=0, end=6),
             dict(speaker='b', start=6, end=13),
             dict(speaker='a', start=13, end=20)]
    assert current_spans(spans, [6, 6, 2], 12) == [
        dict(speaker=1, start=0, end=1), dict(speaker=0, start=1, end=2)]


def test_silent_conversation_does_not_send_reference_speech_to_huit(tmp_path, monkeypatch):
    monkeypatch.setattr('app.audio_pipeline.readiness', lambda kind: None)
    (tmp_path/'voices').mkdir()
    for i in range(2): (tmp_path/'voices'/f'{i}.wav').write_bytes(wav())
    original = wav(2)
    path = tmp_path/'chunk.wav'; path.write_bytes(original)
    class NoSpeech(Ledger):
        async def transcribe(self, clip):
            pytest.fail('Reference speech must not be sent to HUIT as conversation')
    engine = AudioPipelines(NoSpeech())
    monkeypatch.setattr(engine, '_local_spans', lambda *args: [
        dict(speaker='a', start=0, end=5), dict(speaker='b', start=6, end=11)])
    assert asyncio.run(engine.transcribe('local_huit', tmp_path, path)) == []
    assert path.read_bytes() == original
    assert list(tmp_path.glob('*_turn_*.wav')) == []


def test_local_inference_is_bounded_across_simultaneous_groups(tmp_path, monkeypatch):
    import threading
    import time
    monkeypatch.setattr('app.audio_pipeline.readiness', lambda kind: None)
    class Transcriber(Ledger):
        async def transcribe(self, clip):
            await asyncio.sleep(0)
            return clip.parent.name
    engine = AudioPipelines(Transcriber())
    active = 0; peak = 0
    guard = threading.Lock()
    def inference(*args):
        nonlocal active, peak
        with guard:
            active += 1; peak = max(peak, active)
        try:
            time.sleep(0.02)
            return [dict(speaker='a', start=0, end=6), dict(speaker='b', start=6, end=13)]
        finally:
            with guard: active -= 1
    monkeypatch.setattr(engine, '_local_spans', inference)
    folders = []
    for name in ['one', 'two', 'three']:
        folder = tmp_path/name; (folder/'voices').mkdir(parents=True)
        for i in range(2): (folder/'voices'/f'{i}.wav').write_bytes(wav())
        (folder/'chunk.wav').write_bytes(wav(2)); folders.append(folder)
    ticks = 0
    async def ticker():
        nonlocal ticks
        for _ in range(4):
            await asyncio.sleep(0.005); ticks += 1
    async def run():
        return await asyncio.gather(*(engine.transcribe('local_huit', f, f/'chunk.wav') for f in folders), ticker())
    results = asyncio.run(run())
    assert peak == 1 and ticks == 4
    assert [r[0]['text'] for r in results[:3]] == ['one', 'two', 'three']


def test_pyannote_api_input_and_cached_model(monkeypatch):
    """Contract test for model invocation; this does not exercise neural inference."""
    import sys
    import types
    calls = []
    class Tensor:
        def unsqueeze(self, axis):
            assert axis == 0
            return self
        def __truediv__(self, scale):
            assert scale == 32768
            return self
    torch = types.ModuleType('torch'); torch.float32 = 'float32'
    def tensor(samples, dtype):
        assert list(samples) == [-32768, 0, 32767] and dtype == 'float32'
        return Tensor()
    torch.tensor = tensor
    class Pipeline:
        @staticmethod
        def from_pretrained(model, token):
            calls.append(('load', model))
            def apply(audio, num_speakers):
                assert num_speakers == 2 and audio['sample_rate'] == 16000
                assert isinstance(audio['waveform'], Tensor)
                calls.append(('infer',))
                return types.SimpleNamespace(exclusive_speaker_diarization=[
                    (types.SimpleNamespace(start=0.2, end=1.4), 'speaker-a')])
            return apply
    audio = types.ModuleType('pyannote.audio'); audio.Pipeline = Pipeline
    package = types.ModuleType('pyannote'); package.audio = audio
    monkeypatch.setitem(sys.modules, 'torch', torch)
    monkeypatch.setitem(sys.modules, 'pyannote', package)
    monkeypatch.setitem(sys.modules, 'pyannote.audio', audio)
    monkeypatch.delenv('PYANNOTE_MODEL_PATH', raising=False)
    engine = AudioPipelines(Ledger())
    engine._warmup() # Preload and both later requests share one model instance.
    for _ in range(2):
        assert engine._local_spans(16000, b'\x00\x80\x00\x00\xff\x7f') == [
            dict(start=0.2, end=1.4, speaker='speaker-a')]
    assert [c[0] for c in calls] == ['load', 'infer', 'infer']


@pytest.mark.parametrize('huit_configured', [False, True])
def test_missing_local_dependencies_fail_before_huit(tmp_path, monkeypatch, huit_configured):
    # This exercises strict voice detection. Configured contextual fallback is
    # intentionally allowed without Pyannote, and is tested separately.
    monkeypatch.setenv('SPEAKER_FALLBACK', 'off')
    for key in ('HUIT_API_KEY', 'HUIT_TRANSCRIPTION_MODEL', 'HUIT_MODEL'):
        if huit_configured:
            monkeypatch.setenv(key, 'test-only')
        else:
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr('app.audio_pipeline.importlib.util.find_spec', lambda name: None)
    class MustNotCall(Ledger):
        async def transcribe(self, clip):
            pytest.fail('Missing diarization must not fall back to unlabeled HUIT transcription')
    with pytest.raises(ValueError, match='requirements-diarization'):
        asyncio.run(AudioPipelines(MustNotCall()).transcribe('local_huit', tmp_path, tmp_path/'absent.wav'))


def test_original_opening_names_and_roles_are_in_transcript_and_combined_recording(tmp_path):
    class Introductions(Voices):
        async def transcribe(self, kind, folder, path):
            if path.name == 'intro-a.wav':
                return [dict(speaker=0, start=0, end=5, text='My name is Alex and I am the mayor.')]
            if path.name == 'intro-b.wav':
                return [dict(speaker=1, start=0, end=5, text='My name is Jordan and I represent border patrol.')]
            return [dict(speaker=0, start=0, end=1, text='We need housing.')]
    client = TestClient(create_app(tmp_path, Ledger(), Introductions()))
    sid = client.post('/api/sessions', json={'participants':['Alex','Jordan'],'audio_pipeline':'local_huit'}).json()['id']
    for i in range(2):
        assert client.post(f'/api/sessions/{sid}/voices/{i}', files={'file':('voice.wav',wav(),'audio/wav')}).status_code == 200
    for name, start, duration in [('intro-a',0,6),('intro-b',6000,6),('conversation',12000,2)]:
        state = client.post(f'/api/sessions/{sid}/audio', data={'segment_id':name,'start_ms':start,'end_ms':start+duration*1000},
                            files={'file':('audio.wav',wav(duration),'audio/wav')}).json()
        assert state['status'] == 'idle'
    assert len(state['utterances']) == 3
    assert state['utterances'][0]['speaker'] == 'Alex' and 'mayor' in state['utterances'][0]['text']
    assert state['utterances'][1]['speaker'] == 'Jordan' and 'border patrol' in state['utterances'][1]['text']
    with wave.open(io.BytesIO(client.get(f'/api/sessions/{sid}/recording').content), 'rb') as reader:
        assert reader.getnframes()/reader.getframerate() == 14


def test_parallel_transcription_returns_turns_in_voice_time_order(tmp_path, monkeypatch):
    monkeypatch.setattr('app.audio_pipeline.readiness', lambda kind: None)
    (tmp_path/'voices').mkdir()
    for i in range(2): (tmp_path/'voices'/f'{i}.wav').write_bytes(wav())
    path=tmp_path/'chunk.wav';path.write_bytes(wav(3))
    async def run():
        first=asyncio.Event();second=asyncio.Event();completed=[]
        class Transcriber(Ledger):
            async def transcribe(self,clip):
                if clip.stem.endswith('_0'):
                    first.set();await asyncio.wait_for(second.wait(),1)
                else:
                    await first.wait();completed.append('second');second.set()
                    return 'Second speaker'
                completed.append('first');return 'First speaker'
        engine=AudioPipelines(Transcriber())
        monkeypatch.setattr(engine,'_local_spans',lambda *args:[
            dict(speaker='a',start=0,end=6),dict(speaker='b',start=6,end=12),
            dict(speaker='a',start=12,end=13),dict(speaker='b',start=13,end=14)])
        turns=await engine.transcribe('local_huit',tmp_path,path)
        assert completed==['second','first']
        assert [(t['speaker'],t['text']) for t in turns]==[(0,'First speaker'),(1,'Second speaker')]
        assert (tmp_path/'recognition_timings.jsonl').exists()
    asyncio.run(run())
