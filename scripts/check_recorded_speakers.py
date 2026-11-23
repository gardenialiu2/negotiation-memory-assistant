"""Opt-in replay of actual audio through enrollment, voice matching, HUIT and exports.

Requires an authorized local fixture (voices/0.wav, voices/1.wav,
conversation.wav, fixture.json). Audio and detailed reports stay in ignored
sessions/. Uses real HUIT quota. Never treats contextual inference as a voice match.
"""
import argparse
import array
import asyncio
import hashlib
import io
import json
import os
import sys
import time
import wave
import zipfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from app.audio_pipeline import AudioPipelines, read_wav, wav_bytes
from app.main import create_app
from app.provider import Provider


class AudioOnlyProvider(Provider):
    async def analyze(self, state):
        # Only the negotiation ledger is stubbed. ASR and speaker fallback remain real.
        return {'points': [], 'agreements': []}


def attribution_scores(pcm, rate, truth, turns, names, prefix):
    samples = array.array('h', pcm)
    if sys.byteorder != 'little':
        samples.byteswap()
    result = []
    for expected in truth:
        counts = Counter()
        for offset in range(round(expected['start'] * rate), round(expected['end'] * rate), max(1, rate // 50)):
            frame = samples[offset:offset + rate // 50]
            if not frame or sum(x*x for x in frame) / len(frame) < (32768 * .005) ** 2:
                continue
            midpoint = prefix + (offset + len(frame)/2) / rate * 1000
            actual = next((u for u in turns if u['start_ms'] <= midpoint < u['end_ms'] and not u.get('is_introduction')), None)
            counts['voiced_frames'] += 1
            if actual is None or actual['speaker'] == 'Unknown speaker':
                counts['unknown_or_uncovered'] += 1
            elif actual['speaker'] == names[expected['speaker']]:
                counts['correct'] += 1
                counts['correct_inferred' if actual.get('speaker_source') == 'content_fallback' else 'correct_voice'] += 1
            else:
                counts['wrong'] += 1
                counts['wrong_inferred' if actual.get('speaker_source') == 'content_fallback' else 'wrong_voice'] += 1
        total = counts['voiced_frames']
        result.append({'expected_speaker_index': expected['speaker'], 'start': expected['start'], 'end': expected['end'],
                       **dict(counts), 'correct_fraction': counts['correct']/total if total else None,
                       'wrong_fraction': counts['wrong']/total if total else None})
    return result


async def check(args):
    os.environ['SPEAKER_FALLBACK'] = args.fallback
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    fixture = json.loads((args.fixture / 'fixture.json').read_text())
    names = fixture.get('participants', ['Voice A', 'Voice B'])
    reference_paths = [args.fixture / 'voices' / f'{i}.wav' for i in range(2)]
    if args.scenario == 'swapped':
        names = list(reversed(names))
        reference_paths.reverse()
        fixture['turns'] = [{**t, 'speaker': 1-t['speaker']} for t in fixture.get('turns', [])]
    elif args.scenario == 'same_voice':
        reference_paths[1] = reference_paths[0]
    rate, pcm = read_wav(args.fixture / 'conversation.wav')
    references = [read_wav(path) for path in reference_paths]
    if any(r != rate for r, _ in references):
        raise ValueError('Fixture and reference sample rates must match.')
    if args.repeats < 1 or (args.resume and args.repeats != 1):
        raise ValueError('Use at least one repetition; --resume supports one existing session.')
    args.output.mkdir(parents=True, exist_ok=args.resume)
    provider = Provider() if args.ledger == 'live' else AudioOnlyProvider()
    if provider.mode != 'live':
        raise ValueError('Configure APP_MODE=live and the authorized HUIT account.')
    engine = AudioPipelines(provider)
    if args.scenario in ('recognition_failure', 'fallback_failure'):
        original_windows = engine._voice_windows
        def interrupted_windows(folder, path):
            if path.stem == 'part2':
                raise RuntimeError('Deliberate recognition outage for fallback validation')
            return original_windows(folder, path)
        engine._voice_windows = interrupted_windows
    if args.scenario == 'fallback_failure':
        async def interrupted_fallback(*unused):
            raise RuntimeError('Deliberate contextual fallback outage')
        provider.guess_speakers = interrupted_fallback
    started = time.perf_counter()
    await engine.warmup()
    print(json.dumps({'event': 'actual_voice_model_loaded', 'device': engine.device,
                      'seconds': round(time.perf_counter() - started, 2)}), flush=True)
    reports = []
    app = create_app(args.output / 'sessions', provider, engine)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://testserver', timeout=1200) as client:
            for repeat in range(args.repeats):
                if repeat:
                    engine.voice_cache.clear()  # Re-enroll each independent run.
                started = time.perf_counter()
                saved = app.state.store.list() if args.resume else []
                if args.resume and len(saved) != 1:
                    raise ValueError('--resume requires exactly one saved test session.')
                state = saved[0] if saved else (await client.post('/api/sessions', json={'participants': names,
                         'context': fixture.get('context', ''), 'audio_pipeline': 'local_huit'})).json()
                if state['participants'] != names:
                    raise ValueError('Saved session does not match fixture participants.')
                sid = state['id']
                enrolled = bool(saved and state.get('voices_ready'))
                for slot in ([] if enrolled else range(2)):
                    r = await client.post(f'/api/sessions/{sid}/voices/{slot}', files={
                        'file': ('reference.wav', reference_paths[slot].read_bytes(), 'audio/wav')})
                    r.raise_for_status()
                assert (state if enrolled else r.json())['voices_ready']
                segments, offset = [], 0
                for slot, (_, voice) in enumerate(references):
                    end = offset + round(len(voice)/(rate*2)*1000)
                    segments.append((offset, end, voice, slot))
                    offset = end
                prefix = offset
                for frame in range(0, len(pcm)//2, rate*8):
                    piece = pcm[frame*2:(frame+rate*8)*2]
                    end = prefix + round((frame + len(piece)/2)/rate*1000)
                    segments.append((offset, end, piece, None))
                    offset = end
                retries = duplicates = backpressure = 0

                async def drain():
                    nonlocal retries
                    for attempt in range(4):
                        worker = app.state.live_queue.workers.get(sid)
                        if worker:
                            await asyncio.wait_for(worker, 600)
                        if not app.state.live_queue.pending(sid):
                            return
                        if attempt == 3:
                            raise RuntimeError('Processing still failed after 3 saved-audio retries. Inspect retained session logs.')
                        retries += 1
                        await client.post(f'/api/sessions/{sid}/retry')

                for index, (at, end, piece, intro) in enumerate(segments):
                    data = {'segment_id': f'part{index}', 'start_ms': at, 'end_ms': end}
                    if intro is not None:
                        data['intro_index'] = intro
                    async def upload():
                        return await client.post(f'/api/sessions/{sid}/audio/queue', data=data,
                              files={'file': ('actual-recording.wav', wav_bytes(rate, piece), 'audio/wav')})
                    r = await upload()
                    if r.status_code == 429:
                        backpressure += 1
                        await drain()
                        r = await upload()
                    r.raise_for_status()
                    if index in (2, len(segments)-1):
                        (await upload()).raise_for_status()
                        duplicates += 1
                await drain()
                state = (await client.get('/api/sessions/' + sid)).json()
                assert state['status'] == 'idle' and not state['live_audio']['pending']
                assert len(state['audio_segments']) == len(segments)
                assert len({u['id'] for u in state['utterances']}) == len(state['utterances'])
                assert state['processed_through'] == (state['utterances'][-1]['id'] if state['utterances'] else None)
                speech = [u for u in state['utterances'] if not u.get('is_introduction')]
                if args.scenario == 'same_voice':
                    assert not any(u['speaker'] in names and u.get('speaker_source') != 'content_fallback' for u in speech), 'Identical references produced a false acoustic identity'
                if args.scenario in ('recognition_failure', 'fallback_failure'):
                    affected = [u for u in speech if u.get('audio_file') == 'part2.wav']
                    assert affected, 'Recognition failure lost successful transcription'
                    if args.scenario == 'fallback_failure':
                        assert all(u['speaker'] == 'Unknown speaker' for u in affected)
                    else:
                        assert all(u['speaker'] == 'Unknown speaker' or u.get('speaker_source') == 'content_fallback' for u in affected)
                original = b''.join(voice for _, voice in references) + pcm
                r = await client.get(f'/api/sessions/{sid}/recording')
                r.raise_for_status()
                with wave.open(io.BytesIO(r.content)) as reader:
                    assert reader.readframes(reader.getnframes()) == original
                r = await client.get(f'/api/sessions/{sid}/export')
                r.raise_for_status()
                with zipfile.ZipFile(io.BytesIO(r.content)) as archive:
                    manifest = json.loads(archive.read('export-manifest.json'))
                    assert manifest['ready'] and manifest['audio_files'] == len(segments)
                    assert json.loads(archive.read('state.json'))['utterances'] == state['utterances']
                    for index, (_, _, piece, _) in enumerate(segments):
                        assert archive.read(f'audio/part{index}.wav') == wav_bytes(rate, piece)
                report = {'run': repeat+1, 'session': sid, 'resumed':args.resume, 'scenario':args.scenario, 'fallback': args.fallback, 'ledger': args.ledger,
                          'actual_voice_model': True, 'actual_huit_transcription': True,
                          'audio_seconds': len(pcm)/(2*rate), 'elapsed_seconds': round(time.perf_counter()-started, 2),
                          'audio_segments': len(segments), 'transcript_turns': len(state['utterances']),
                          'speaker_sources': dict(Counter(u.get('speaker_source') for u in state['utterances'] if not u.get('is_introduction'))),
                          'attribution': attribution_scores(pcm, rate, fixture.get('turns', []), state['utterances'], names, prefix),
                          'all_audio_bytes_preserved': True, 'zip_verified': True, 'duplicate_uploads': duplicates,
                          'processing_retries': retries, 'queue_full_retries': backpressure,
                          'source_audio_sha256': hashlib.sha256(pcm).hexdigest()}
                reports.append(report)
                (args.output/'report.json').write_text(json.dumps({'scope': fixture.get('scope', 'Authorized prerecorded audio; not a live microphone rehearsal.'),
                    'runs': reports}, indent=2))
                print(json.dumps(report), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixture', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--fallback', choices=['auto', 'off'], default='auto')
    parser.add_argument('--ledger', choices=['live', 'stub'], default='live')
    parser.add_argument('--scenario', choices=['normal', 'swapped', 'same_voice', 'recognition_failure', 'fallback_failure'], default='normal')
    parser.add_argument('--resume', action='store_true', help='Resume one saved test after interruption; identical uploads are retried by ID.')
    asyncio.run(check(parser.parse_args()))
