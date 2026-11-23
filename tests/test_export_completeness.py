import asyncio
import hashlib
import io
import json
import wave
import zipfile

import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.provider import pad_short_audio
from app.exports import binary_chunks
from test_audio_pipeline import Ledger, wav


def unpack(response):
    assert response.status_code == 200
    return zipfile.ZipFile(io.BytesIO(response.content))


def test_binary_audio_download_uses_bounded_blocks_even_with_many_newline_bytes():
    original = b'\n' * (1024 * 1024 + 17)
    chunks = list(binary_chunks(io.BytesIO(original)))
    assert len(chunks) == 17
    assert b''.join(chunks) == original
    assert max(map(len, chunks)) == 64 * 1024


def test_failed_transcription_export_keeps_audio_and_identifies_missing_text(tmp_path):
    class Failure(Ledger):
        async def transcribe(self, *args):
            raise ValueError('Transcription service unavailable')
    client = TestClient(create_app(tmp_path, Failure()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B']}).json()['id']
    original = wav(8)
    client.post(f'/api/sessions/{sid}/audio', data={'speaker': 'A', 'start_ms': 0,
                'end_ms': 8000, 'segment_id': 'ending'}, files={'file': ('x.wav', original)})
    status = client.get(f'/api/sessions/{sid}/export-status').json()
    assert not status['ready'] and status['pending_transcription_ids'] == ['ending']
    with unpack(client.get(f'/api/sessions/{sid}/export')) as archive:
        assert archive.read('audio/ending.wav') == original
        assert archive.read('transcript.txt') == b''
        assert archive.read('EXPORT-STATUS.txt').startswith(b'INCOMPLETE')
        manifest = json.loads(archive.read('export-manifest.json'))
        assert manifest['audio'][0]['sha256'] == hashlib.sha256(original).hexdigest()
        assert manifest['audio_duration_seconds'] == 8


def test_short_clip_upload_padding_keeps_original_samples_and_saved_file(tmp_path):
    path = tmp_path / 'switch.wav'
    original = wav(.081, rate=44100)
    path.write_bytes(original)
    padded = pad_short_audio(path)
    assert path.read_bytes() == original
    with wave.open(io.BytesIO(original)) as before, wave.open(io.BytesIO(padded)) as after:
        assert after.getnframes() / after.getframerate() == .2
        assert after.readframes(before.getnframes()) == before.readframes(before.getnframes())
        assert not any(after.readframes(after.getnframes()))
    path.write_bytes(wav(.1))
    assert pad_short_audio(path) is None


def test_no_speech_at_the_end_is_complete_without_inventing_transcript(tmp_path):
    class Silent(Ledger):
        async def transcribe(self, *args):
            return ''
    client = TestClient(create_app(tmp_path, Silent()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B']}).json()['id']
    client.post(f'/api/sessions/{sid}/audio', data={'speaker': 'A', 'start_ms': 0,
                'end_ms': 8000, 'segment_id': 'silence'}, files={'file': ('x.wav', wav(8))})
    status = client.get(f'/api/sessions/{sid}/export-status').json()
    assert status['ready'] and status['transcript_turns'] == 0
    assert status['audio_duration_seconds'] == 8


def test_queue_backup_contains_unprocessed_tail_and_failed_ledger(tmp_path):
    async def run():
        entered, release = asyncio.Event(), asyncio.Event()
        class Voices:
            async def transcribe(self, kind, folder, path):
                entered.set()
                await release.wait()
                return [dict(speaker=0, start=0, end=8, text='The final words.')]
        app = create_app(tmp_path, Ledger(), Voices())
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://testserver') as client:
                sid = (await client.post('/api/sessions', json={'participants': ['A', 'B'], 'audio_pipeline': 'local_huit'})).json()['id']
                for i in range(2):
                    await client.post(f'/api/sessions/{sid}/voices/{i}', files={'file': ('v.wav', wav(3))})
                original = wav(8)
                await client.post(f'/api/sessions/{sid}/audio/queue', data={'segment_id': 'tail', 'start_ms': 0, 'end_ms': 8000}, files={'file': ('x.wav', original)})
                await entered.wait()
                with unpack(await client.get(f'/api/sessions/{sid}/export')) as archive:
                    manifest = json.loads(archive.read('export-manifest.json'))
                    assert not manifest['ready'] and manifest['pending_transcription_ids'] == ['tail']
                    assert archive.read('audio/tail.wav') == original
                release.set()
                await app.state.live_queue.workers[sid]
                assert (await client.get(f'/api/sessions/{sid}/export-status')).json()['ready']
    asyncio.run(run())


def test_missing_or_untracked_audio_cannot_be_reported_complete(tmp_path):
    client = TestClient(create_app(tmp_path, Ledger()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B']}).json()['id']
    (tmp_path / sid / 'audio' / 'orphan.wav').write_bytes(wav(2))
    status = client.get(f'/api/sessions/{sid}/export-status').json()
    assert not status['ready'] and status['untracked_audio_files'] == ['orphan.wav']


def test_echoed_request_metadata_does_not_block_saved_audio_after_model_repair(tmp_path):
    class Echo(Ledger):
        async def transcribe(self, *args):
            return 'The ending is preserved.'
        async def analyze(self, state):
            return {'points': [], 'agreements': [], 'final_review': False,
                    'context_utterances': state['utterances']}
    client = TestClient(create_app(tmp_path, Echo()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B']}).json()['id']
    response = client.post(f'/api/sessions/{sid}/audio', data={'speaker': 'A', 'start_ms': 0,
                'end_ms': 8000, 'segment_id': 'ending'}, files={'file': ('x.wav', wav(8))})
    state = response.json()
    assert state['status'] == 'idle' and state['utterances'][-1]['text'] == 'The ending is preserved.'
    assert client.get(f'/api/sessions/{sid}/export-status').json()['ready']


def test_disk_full_during_audio_write_is_retryable_without_a_partial_recording(tmp_path, monkeypatch):
    import errno
    from pathlib import Path
    class Speech(Ledger):
        async def transcribe(self, *args):
            return 'The recording survives a full disk.'
    client = TestClient(create_app(tmp_path, Speech()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B']}).json()['id']
    original_write = Path.write_bytes
    failed = False
    def full_disk(path, body):
        nonlocal failed
        if path.suffix == '.upload' and not failed:
            failed = True
            original_write(path, body[:20])
            raise OSError(errno.ENOSPC, 'Injected full disk')
        return original_write(path, body)
    monkeypatch.setattr(Path, 'write_bytes', full_disk)
    original = wav(8)
    fields = {'speaker': 'A', 'start_ms': 0, 'end_ms': 8000, 'segment_id': 'tail'}
    r = client.post(f'/api/sessions/{sid}/audio', data=fields, files={'file': ('x.wav', original)})
    assert r.status_code == 507 and 'storage is full' in r.json()['detail']
    assert not (tmp_path / sid / 'audio' / 'tail.wav').exists()
    assert not (tmp_path / sid / 'audio' / 'tail.upload').exists()
    r = client.post(f'/api/sessions/{sid}/audio', data=fields, files={'file': ('x.wav', original)})
    assert r.status_code == 200 and r.json()['status'] == 'idle'
    assert len(r.json()['utterances']) == 1
    assert (tmp_path / sid / 'audio' / 'tail.wav').read_bytes() == original


def test_legacy_transcription_crops_are_preserved_without_double_counting_recording(tmp_path):
    class Speech(Ledger):
        async def transcribe(self, *args):
            return 'Keep the original and its derived crop.'
    client = TestClient(create_app(tmp_path, Speech()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B']}).json()['id']
    client.post(f'/api/sessions/{sid}/audio', data={'speaker': 'A', 'start_ms': 0,
                'end_ms': 8000, 'segment_id': 'original'}, files={'file': ('x.wav', wav(8))})
    crop = wav(2)
    (tmp_path / sid / 'audio' / 'original_turn_0.wav').write_bytes(crop)
    (tmp_path / sid / 'derived-audio.jsonl').write_text(json.dumps({'filename': 'original_turn_0.wav', 'source': 'original.wav'})+'\n')
    status = client.get(f'/api/sessions/{sid}/export-status').json()
    assert status['ready'] and status['audio_duration_seconds'] == 8
    assert status['recorded_audio_files'] == 1 and status['audio_files'] == 2
    assert status['derived_audio_files'] == ['original_turn_0.wav']
    with unpack(client.get(f'/api/sessions/{sid}/export')) as archive:
        assert archive.read('audio/original_turn_0.wav') == crop


def test_an_untracked_upload_cannot_hide_behind_a_derived_clip_filename(tmp_path):
    class Speech(Ledger):
        async def transcribe(self, *args):
            return 'Keep the original recording.'
    client = TestClient(create_app(tmp_path, Speech()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B']}).json()['id']
    client.post(f'/api/sessions/{sid}/audio', data={'speaker': 'A', 'start_ms': 0,
                'end_ms': 8000, 'segment_id': 'original'}, files={'file': ('x.wav', wav(8))})
    (tmp_path / sid / 'audio' / 'original_turn_0.wav').write_bytes(wav(2))
    status = client.get(f'/api/sessions/{sid}/export-status').json()
    assert not status['ready'] and status['untracked_audio_files'] == ['original_turn_0.wav']


def test_truncated_wav_cannot_be_reported_as_a_complete_export(tmp_path):
    from app.audio_pipeline import read_wav
    from app.provider import is_digital_silence
    import pytest
    client = TestClient(create_app(tmp_path, Ledger()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B']}).json()['id']
    path = tmp_path / sid / 'audio' / 'damaged.wav'
    path.write_bytes(wav(8)[:-100])
    with pytest.raises(ValueError, match='truncated'):
        read_wav(path)
    assert not is_digital_silence(path)
    status = client.get(f'/api/sessions/{sid}/export-status').json()
    assert not status['ready'] and status['invalid_audio_files'] == ['damaged.wav']


def test_queue_disk_full_keeps_the_upload_retryable_and_unacknowledged(tmp_path, monkeypatch):
    import errno
    from pathlib import Path
    class Voices:
        async def transcribe(self, *args):
            return [dict(speaker=0, start=0, end=1, text='The saved ending.')]
    app = create_app(tmp_path, Ledger(), Voices())
    original_write = Path.write_bytes
    fail = True
    def full_disk(path, body):
        nonlocal fail
        if path.suffix == '.upload' and fail:
            fail = False
            original_write(path, body[:20])
            raise OSError(errno.ENOSPC, 'Injected full disk')
        return original_write(path, body)
    with TestClient(app) as client:
        sid = client.post('/api/sessions', json={'participants': ['A', 'B'], 'audio_pipeline': 'local_huit'}).json()['id']
        for slot in range(2):
            client.post(f'/api/sessions/{sid}/voices/{slot}', files={'file': ('v.wav', wav(3))})
        monkeypatch.setattr(Path, 'write_bytes', full_disk)
        original = wav(8)
        fields = {'start_ms': 0, 'end_ms': 8000, 'segment_id': 'tail'}
        r = client.post(f'/api/sessions/{sid}/audio/queue', data=fields, files={'file': ('x.wav', original)})
        assert r.status_code == 507 and app.state.live_queue.jobs(sid) == []
        assert not (tmp_path / sid / 'audio' / 'tail.wav').exists()
        assert not (tmp_path / sid / 'audio' / 'tail.upload').exists()
        assert client.post(f'/api/sessions/{sid}/audio/queue', data=fields, files={'file': ('x.wav', original)}).status_code == 202
        with unpack(client.get(f'/api/sessions/{sid}/export')) as archive:
            assert archive.read('audio/tail.wav') == original


def test_full_disk_during_state_save_reports_recoverable_error_and_retains_audio(tmp_path, monkeypatch):
    import errno
    from pathlib import Path
    class Speech(Ledger):
        async def transcribe(self, *args):
            return 'Preserve this recording.'
    client = TestClient(create_app(tmp_path, Speech()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B']}).json()['id']
    original_write = Path.write_text
    fail = True
    def full_disk(path, text, *args, **kwargs):
        nonlocal fail
        if path.name == 'state.tmp' and fail:
            fail = False
            raise OSError(errno.ENOSPC, 'Injected metadata failure')
        return original_write(path, text, *args, **kwargs)
    monkeypatch.setattr(Path, 'write_text', full_disk)
    original = wav(8)
    fields = {'speaker': 'A', 'start_ms': 0, 'end_ms': 8000, 'segment_id': 'tail'}
    r = client.post(f'/api/sessions/{sid}/audio', data=fields, files={'file': ('x.wav', original)})
    assert r.status_code == 507
    assert (tmp_path / sid / 'audio' / 'tail.wav').read_bytes() == original
    retried = client.post(f'/api/sessions/{sid}/audio', data=fields, files={'file': ('x.wav', original)}).json()
    assert retried['status'] == 'idle' and len(retried['utterances']) == len(retried['audio_segments']) == 1


def test_nested_original_transcripts_and_export_reports_are_preserved(tmp_path):
    client = TestClient(create_app(tmp_path, Ledger()))
    sid = client.post('/api/sessions', json={'participants': ['A', 'B']}).json()['id']
    history = tmp_path / sid / 'original-export'
    history.mkdir()
    originals = {'transcript.txt': b'The old transcript must survive.',
                 'export-manifest.json': b'{"original": true}',
                 'EXPORT-STATUS.txt': b'The original export report.'}
    for name, contents in originals.items():
        (history / name).write_bytes(contents)
    with unpack(client.get(f'/api/sessions/{sid}/export')) as archive:
        for name, contents in originals.items():
            assert archive.read('original-export/' + name) == contents
        assert archive.read('transcript.txt') == b''
        assert json.loads(archive.read('export-manifest.json'))['session_id'] == sid
