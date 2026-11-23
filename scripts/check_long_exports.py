"""Accelerated recording/export integrity test; synthetic audio and provider stubs.

Uses real PCM bytes, durable upload queues, restarts and ZIP/WAV endpoints.
Does not measure real-time microphones, recognition accuracy or HUIT throughput.
"""
import argparse
import asyncio
import hashlib
import io
import json
import shutil
import struct
import sys
import time
import wave
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from app.main import create_app


def wav(index, frames, rate):
    out = io.BytesIO()
    pcm = struct.pack('<h', index + 1) * frames
    with wave.open(out, 'wb') as writer:
        writer.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        writer.writeframes(pcm)
    return out.getvalue(), pcm


class Ledger:
    mode, model = 'demo', 'export-integrity-stub'

    async def analyze(self, state):
        return {'points': [], 'agreements': []}


class Voices:
    def __init__(self, fail_at, pause_at):
        self.fail_at, self.pause_at = fail_at, pause_at
        self.failed = self.paused = False
        self.entered = asyncio.Event()

    async def transcribe(self, kind, folder, path):
        index = int(path.stem.removeprefix('part'))
        if index == self.pause_at and not self.paused:
            self.paused = True
            self.entered.set()
            await asyncio.Event().wait()  # Interrupted by an actual backend restart.
        if index == self.fail_at and not self.failed:
            self.failed = True
            raise ValueError('Injected temporary transcription failure near the ending')
        with wave.open(str(path)) as reader:
            seconds = reader.getnframes() / reader.getframerate()
        return [dict(speaker=index % 2, start=0, end=seconds, text=f'CHUNK {index} END {index}')]


async def run(minutes, root, rate):
    started = time.perf_counter()
    count = minutes * 60 // 8
    voices = Voices(count - 4, count // 2)
    app = create_app(root, Ledger(), voices)
    hashes, pcm_hash = {}, hashlib.sha256()
    full_frames = count * 8 * rate + round(.081 * rate)
    retries = duplicates = backpressure = 0
    sid = None

    async def drain(client):
        nonlocal retries
        worker = app.state.live_queue.workers.get(sid)
        if worker:
            await asyncio.wait_for(worker, 60)
        if app.state.live_queue.pending(sid):
            await client.post(f'/api/sessions/{sid}/retry')
            retries += 1
            await asyncio.wait_for(app.state.live_queue.workers[sid], 60)

    # Closing the first lifespan cancels an in-flight chunk; the new backend must
    # recover its saved upload before accepting the second half of the recording.
    for first, stop in ((0, count // 2 + 1), (count // 2 + 1, count + 1)):
        if first:
            app = create_app(root, Ledger(), voices)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://testserver') as client:
                if sid is None:
                    r = await client.post('/api/sessions', json={'participants': ['Test A', 'Test B'], 'audio_pipeline': 'local_huit'})
                    sid = r.json()['id']
                    voice, _ = wav(0, rate * 3, rate)
                    for slot in range(2):
                        r = await client.post(f'/api/sessions/{sid}/voices/{slot}', files={'file': ('v.wav', voice)})
                        r.raise_for_status()
                else:
                    await drain(client)
                for index in range(first, stop):
                    frames = rate * 8 if index < count else round(.081 * rate)
                    body, pcm = wav(index, frames, rate)
                    hashes[f'audio/part{index}.wav'] = hashlib.sha256(body).hexdigest()
                    pcm_hash.update(pcm)
                    data = {'segment_id': f'part{index}', 'start_ms': index * 8000,
                            'end_ms': index * 8000 + (8000 if index < count else 81)}
                    async def upload():
                        return await client.post(f'/api/sessions/{sid}/audio/queue', data=data, files={'file': ('x.wav', body)})
                    response = await upload()
                    if response.status_code == 429:
                        backpressure += 1
                        await drain(client)
                        response = await upload()
                    assert response.status_code == 202, response.text
                    if index % 40 == 0:
                        assert (await upload()).status_code == 202
                        duplicates += 1
                if not first:
                    await asyncio.wait_for(voices.entered.wait(), 60)
                    status = (await client.get(f'/api/sessions/{sid}/export-status')).json()
                    assert not status['ready'] and status['pending_transcription_ids']
                    with zipfile.ZipFile(io.BytesIO((await client.get(f'/api/sessions/{sid}/export')).content)) as archive:
                        assert archive.read(f'audio/part{count // 2}.wav')
                        assert archive.read('EXPORT-STATUS.txt').startswith(b'INCOMPLETE')
                    continue
                await drain(client)
                state = (await client.get('/api/sessions/' + sid)).json()
                assert state['status'] == 'idle' and not state['live_audio']['pending']
                assert len(state['audio_segments']) == len(state['utterances']) == count + 1
                assert [u['text'] for u in state['utterances']] == [f'CHUNK {i} END {i}' for i in range(count + 1)]
                assert state['processed_through'] == f'u{count + 1}'
                response = await client.get(f'/api/sessions/{sid}/recording')
                with wave.open(io.BytesIO(response.content)) as reader:
                    assert reader.getnframes() == full_frames
                    assert hashlib.sha256(reader.readframes(full_frames)).hexdigest() == pcm_hash.hexdigest()
                response = await client.get(f'/api/sessions/{sid}/export')
                with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
                    manifest = json.loads(archive.read('export-manifest.json'))
                    assert manifest['ready'] and manifest['audio_files'] == count + 1
                    for name, digest in hashes.items():
                        assert hashlib.sha256(archive.read(name)).hexdigest() == digest
                    exported = json.loads(archive.read('state.json'))
                    assert exported['utterances'] == state['utterances']
                    assert archive.read('transcript.txt').decode().endswith(f'CHUNK {count} END {count}')
    return {'minutes': minutes, 'extra_final_clip_ms': 81, 'sample_rate': rate,
            'segments': count + 1, 'transcript_turns': count + 1, 'pcm_frames': full_frames,
            'pcm_sha256': pcm_hash.hexdigest(), 'zip_audio_checksums_match': True,
            'combined_recording_matches_every_sample': True, 'final_transcript_marker_present': True,
            'backend_restart_recovered': True, 'transcription_failure_retried': retries,
            'duplicate_uploads': duplicates, 'queue_backpressure_retries': backpressure,
            'elapsed_seconds': round(time.perf_counter() - started, 2),
            'scope': 'Accelerated PCM/queue/export integrity; stub recognition and ledger, no microphone or HUIT calls.'}


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--minutes', type=int, nargs='+', default=[30, 60])
    parser.add_argument('--rate', type=int, default=16000)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    reports = []
    for minutes in args.minutes:
        report = await run(minutes, args.output / f'{minutes}min', args.rate)
        reports.append(report)
        (args.output / 'report.json').write_text(json.dumps(reports, indent=2))
        print(json.dumps(report), flush=True)
        # Keep measured results, not hundreds of MB of regenerable test audio.
        shutil.rmtree(args.output / f'{minutes}min')


if __name__ == '__main__':
    asyncio.run(main())
