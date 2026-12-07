"""Pyannote speaker detection with HUIT transcription.

Live transcription uses full audio chunks in parallel with cached voice embeddings.
The legacy cropped-diarization adapter remains for providers without timed ASR.
"""
import asyncio
import array
import importlib.util
import io
import os
import sys
import threading
import wave
import time
import json
from collections import defaultdict


PIPELINES = ('manual', 'local_huit')


def content_fallback_enabled():
    return os.getenv('SPEAKER_FALLBACK', 'auto').lower() not in ('off', 'manual', '0')


def recognition_problem():
    try:
        installed = bool(importlib.util.find_spec('torch') and importlib.util.find_spec('pyannote.audio'))
    except (ModuleNotFoundError, ValueError):
        installed = False
    if not installed:
        return 'Install requirements-diarization.txt on the server.'
    if not (os.getenv('HF_TOKEN') or os.getenv('PYANNOTE_MODEL_PATH')):
        return 'Download the Pyannote model, or accept its Hugging Face conditions and set HF_TOKEN.'
    return None


def readiness(kind):
    if kind == 'manual':
        return None
    if kind != 'local_huit':
        return 'Unknown audio pipeline.'
    # Missing voice-model setup need not block transcription plus contextual speaker inference.
    problem = recognition_problem()
    fallback_configured = content_fallback_enabled() and all(os.getenv(k) for k in
        ('HUIT_API_KEY', 'HUIT_TRANSCRIPTION_MODEL', 'HUIT_MODEL'))
    if problem and not fallback_configured:
        return problem
    if not all(os.getenv(k) for k in ('HUIT_API_KEY', 'HUIT_TRANSCRIPTION_MODEL')):
        return 'Configure HUIT_API_KEY and HUIT_TRANSCRIPTION_MODEL.'
    return None


def read_wav(path):
    try:
        with wave.open(str(path), 'rb') as reader:
            if reader.getnchannels() != 1 or reader.getsampwidth() != 2 or reader.getcomptype() != 'NONE':
                raise ValueError('Use mono 16-bit PCM WAV audio.')
            rate = reader.getframerate()
            frames = reader.getnframes()
            data = reader.readframes(frames)
            if len(data) != frames * 2:
                raise ValueError('WAV recording is truncated. Original audio is retained; retry the upload.')
            if not rate or not data or len(data) % 2:
                raise ValueError('Audio contains no complete samples.')
            return rate, data
    except (wave.Error, EOFError):
        raise ValueError('Invalid WAV recording. Original audio is retained.') from None


def wav_bytes(rate, data):
    output = io.BytesIO()
    with wave.open(output, 'wb') as writer:
        writer.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        writer.writeframes(data)
    return output.getvalue()


def reference_audio(folder, path):
    recordings = [read_wav(folder / 'voices' / f'{i}.wav') for i in range(2)]
    recordings.append(read_wav(path))
    rate = recordings[0][0]
    if any(r != rate for r, _ in recordings):
        raise ValueError('Microphone sample rate changed. Start a new session and repeat the opening introductions with the current microphone.')
    durations = [len(data) / (2 * rate) for _, data in recordings]
    prefix = sum(durations[:2])
    data = b''.join(data for _, data in recordings)
    if len(data) > 24 * 1024 * 1024:
        raise ValueError('Audio plus voice samples exceeds the processing limit.')
    return rate, data, durations, prefix


def anchor_speakers(spans, durations):
    """Require independently recognizable and distinct voices in both references."""
    anchors = []
    offset = 0
    for duration in durations[:2]:
        weights = defaultdict(float)
        for s in spans:
            overlap = max(0, min(s['end'], offset + duration) - max(s['start'], offset))
            weights[s['speaker']] += overlap
        weights = {k: v for k, v in weights.items() if v > 0}
        if not weights:
            raise ValueError('A voice introduction contained no detected speech. Start a new session and repeat the opening introductions.')
        label = max(weights, key=weights.get)
        if weights[label] < 0.5 or weights[label] < sum(weights.values()) * 0.7:
            raise ValueError('Voice introduction is unclear or contains multiple voices. Start a new session and repeat the opening introductions.')
        anchors.append(label)
        offset += duration
    if anchors[0] == anchors[1]:
        raise ValueError('Could not distinguish the two voice samples. Start a new session and record each opening introduction alone.')
    return {label: index for index, label in enumerate(anchors)}


def current_spans(spans, durations, prefix):
    mapping = anchor_speakers(spans, durations)
    result = []
    for s in spans:
        start, end = max(prefix, s['start']), min(prefix + durations[2], s['end'])
        if end <= start:
            continue
        if s['speaker'] not in mapping:
            raise ValueError('An unrecognized third voice was detected. Review the recording or start a new session with clearer introductions.')
        result.append({**s, 'speaker': mapping[s['speaker']], 'start': start-prefix, 'end': end-prefix})
    return result


class AudioPipelines:
    def __init__(self, provider):
        self.provider = provider
        self.pipeline = None
        self.device = None
        self.voice_cache = {}
        self.transcription_slots = asyncio.Semaphore(3)
        self.model_lock = threading.Lock()
        # Local inference is bounded across groups and never blocks the event loop.
        self.local_slots = asyncio.Semaphore(1)

    def _ensure_pipeline(self):
        import torch
        from pyannote.audio import Pipeline
        if self.pipeline is None:
            try:
                self.pipeline = Pipeline.from_pretrained(
                    os.getenv('PYANNOTE_MODEL_PATH') or 'pyannote/speaker-diarization-community-1',
                    token=os.getenv('HF_TOKEN'))
            except Exception:
                raise ValueError('Cannot load Pyannote. Check model access, HF_TOKEN and the local installation.') from None
        if self.device is None:
            requested = os.getenv('PYANNOTE_DEVICE', 'auto').lower()
            cuda = getattr(torch, 'cuda', None)
            device = ('cuda' if cuda and cuda.is_available() else 'cpu') if requested == 'auto' else requested
            if device not in ('cpu', 'cuda', 'mps'):
                raise ValueError('PYANNOTE_DEVICE must be auto, cpu, cuda, or mps.')
            if device != 'cpu':
                try:
                    self.pipeline.to(torch.device(device))
                except Exception:
                    raise ValueError('Cannot use the configured Pyannote device. Configure an available device or use cpu.') from None
            self.device = device

    async def warmup(self):
        # Load weights while participants open the page / introduce themselves.
        # No audio, voice samples or HUIT requests are needed for preloading.
        async with self.local_slots:
            await asyncio.to_thread(self._warmup)

    def _warmup(self):
        with self.model_lock:
            self._ensure_pipeline()

    def _local_spans(self, rate, pcm):
        with self.model_lock:
            import torch
            self._ensure_pipeline()
            samples = array.array('h', pcm)
            if sys.byteorder != 'little':
                samples.byteswap()
            waveform = torch.tensor(samples, dtype=torch.float32).unsqueeze(0) / 32768
            # References contain both speakers; do not force two voices on each chunk alone.
            output = self.pipeline({'waveform': waveform, 'sample_rate': rate}, num_speakers=2)
            return [{'start': float(turn.start), 'end': float(turn.end), 'speaker': str(label)}
                    for turn, label in output.exclusive_speaker_diarization]

    def _voice_windows(self, folder, path):
        """Use enrolled embeddings directly; no repeated diarization/clustering.

        Pyannote 4's pipeline embedding inference accepts mono waveform batches.
        Cache references by content, not by speaker name, to isolate sessions and retries.
        """
        import hashlib
        import numpy as np
        import torch
        import torchaudio
        with self.model_lock:
            self._ensure_pipeline()
            if self.device == 'cpu':
                torch.set_num_threads(int(os.getenv('PYANNOTE_CPU_THREADS', '2')))
            embedding = self.pipeline._embedding
            def waveform(file):
                rate, pcm = read_wav(file)
                samples = array.array('h', pcm)
                if sys.byteorder != 'little': samples.byteswap()
                value = torch.tensor(samples, dtype=torch.float32).unsqueeze(0) / 32768
                if rate != embedding.sample_rate:
                    value = torchaudio.functional.resample(value, rate, embedding.sample_rate)
                return value
            references = [folder/'voices'/f'{i}.wav' for i in range(2)]
            key = (str(folder.resolve()), *(hashlib.sha256(p.read_bytes()).hexdigest() for p in references))
            if key not in self.voice_cache:
                vectors = np.vstack([embedding(waveform(p).unsqueeze(0)) for p in references])
                vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-10)
                if len(self.voice_cache) >= 128: self.voice_cache.pop(next(iter(self.voice_cache)))
                self.voice_cache[key] = vectors
            references = self.voice_cache[key]
            # Similar enrollment samples cannot establish two distinct identities.
            distinct = np.isfinite(references).all() and float(references[0] @ references[1]) < .85
            x = waveform(path); rate = embedding.sample_rate
            n = x.shape[-1]; width = 2*rate; step = rate//2
            windows, times = [], []
            for offset in range(0, n, step):
                offset = min(offset, max(0, n-width)); end = min(n, offset+width)
                sample = x[:, offset:end]
                windows.append(torch.nn.functional.pad(sample, (0, width-sample.shape[-1])))
                times.append((offset/rate, end/rate))
                if end == n: break
            scores = []
            for offset in range(0, len(windows), 8):
                vectors = embedding(torch.stack(windows[offset:offset+8]))
                vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-10)
                scores.extend((vectors @ references.T).tolist())
            return [dict(start=a, end=b, scores=s if distinct else [0, 0])
                    for (a, b), s in zip(times, scores)]

    async def _transcribe_complete(self, folder, path):
        rate, pcm = read_wav(path); duration = len(pcm)/(2*rate)
        if not any(pcm):
            return []  # Preserve the WAV, but do not hallucinate words over digital silence.
        started = time.perf_counter()
        async def recognize():
            async with self.local_slots:
                try:
                    problem = recognition_problem()
                    if problem:
                        raise ValueError(problem)
                    return await asyncio.to_thread(self._voice_windows, folder, path)
                except Exception as exc:
                    # Recognition failure must never discard a successful transcript.
                    with (folder/'recognition_timings.jsonl').open('a') as log:
                        log.write(json.dumps(dict(audio_file=path.name, speaker_warning=type(exc).__name__))+'\n')
                    return []
        async def transcribe():
            async with self.transcription_slots:
                return await self.provider.transcribe_timed(path)
        tasks = [asyncio.create_task(recognize()), asyncio.create_task(transcribe())]
        try:
            windows, words = await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                if not task.done(): task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        turns = timed_turns(words, windows, duration)
        with (folder/'recognition_timings.jsonl').open('a') as log:
            log.write(json.dumps(dict(audio_file=path.name, audio_s=duration, device=self.device,
                strategy='cached_voice_embeddings_full_chunk_asr', total_s=round(time.perf_counter()-started, 3)))+'\n')
        return turns

    async def transcribe(self, kind, folder, path):
        if kind != 'local_huit':
            raise ValueError('Unknown automatic audio pipeline.')
        problem = readiness(kind)
        if problem:
            raise ValueError(problem)
        if not all((folder/'voices'/f'{i}.wav').is_file() for i in range(2)):
            raise ValueError('Both opening introductions must finish saving before automatic transcription can start.')
        if hasattr(self.provider, 'transcribe_timed'):
            return await self._transcribe_complete(folder, path)
        started = time.perf_counter()
        rate, pcm, durations, prefix = reference_audio(folder, path)
        async with self.local_slots:
            inference_started = time.perf_counter()
            spans = await asyncio.to_thread(self._local_spans, rate, pcm)
        detected_at = time.perf_counter()
        spans = current_spans(spans, durations, prefix)
        # Join adjacent fragments of the same voice to avoid tiny redundant API calls.
        merged = []
        for span in sorted(spans, key=lambda s: (s['start'], s['end'])):
            if merged and merged[-1]['speaker'] == span['speaker'] and 0 <= span['start']-merged[-1]['end'] <= .15:
                merged[-1]['end'] = span['end']
            else:
                merged.append(dict(span))

        async def transcribe_turn(i, span):
            start = int((prefix + span['start']) * rate) * 2
            end = int((prefix + span['end']) * rate) * 2
            clip = path.parent / f'{path.stem}_turn_{i}.wav'
            clip.write_bytes(wav_bytes(rate, pcm[start:end]))
            with (folder/'derived-audio.jsonl').open('a') as log:
                log.write(json.dumps({'filename': clip.name, 'source': path.name})+'\n')
            async with self.transcription_slots:
                text = await self.provider.transcribe(clip)
            return {**span, 'text': text.strip()}

        # gather retains chronological input order even if later API calls finish first.
        tasks = [asyncio.create_task(transcribe_turn(i, span)) for i, span in enumerate(merged)]
        try:
            turns = await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        finished = time.perf_counter()
        metrics = dict(audio_file=path.name, audio_s=durations[2], device=self.device,
                       inference_queue_s=round(inference_started-started, 3),
                       recognition_s=round(detected_at-inference_started, 3),
                       transcription_s=round(finished-detected_at, 3), total_s=round(finished-started, 3))
        with (folder/'recognition_timings.jsonl').open('a') as log:
            log.write(json.dumps(metrics)+'\n')
        return [turn for turn in turns if turn['text']]


def timed_turns(words, windows, duration):
    """Keep every ASR word even when voice identity is unavailable or uncertain."""
    import math
    import re
    turns = []
    previous_end = 0
    for word in words:
        text = str(word.get('text', '')).strip()
        if not text: continue
        start = max(previous_end, float(word['start']))
        end = min(duration, float(word['end']) if word.get('end') is not None else duration)
        if math.isfinite(start) and math.isfinite(end) and 0 <= end <= duration and end <= start:
            if turns:
                turns[-1]['text'] = re.sub(r'\s+([,.;:!?])', r'\1', turns[-1]['text']+' '+text)
                continue
            end = min(duration, start+.001)
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= duration):
            raise ValueError('Transcription returned invalid word timestamps. Audio is saved; retry.')
        midpoint = (start+end)/2
        candidates = [w for w in windows if w['start'] <= midpoint <= w['end']]
        window = min(candidates, key=lambda w: abs((w['start']+w['end'])/2-midpoint)) if candidates else None
        def confident(scores):
            if not all(math.isfinite(s) for s in scores): return None
            best = max(range(2), key=lambda i: scores[i])
            return best if scores[best] >= .25 and abs(scores[0]-scores[1]) >= .08 else None
        speaker = confident(window['scores']) if window else None
        if end-start >= 1.2:
            # Some gateways supply phrase timestamps, not word timestamps. A phrase
            # may begin in silence, so inspect its interval rather than only its center.
            evidence = []
            for w in windows:
                overlap = min(end, w['end'])-max(start, w['start'])
                label = confident(w['scores'])
                if (overlap >= min(.5, (end-start)/2) and label is not None
                        and start <= (w['start']+w['end'])/2 <= end
                        and max(w['scores']) >= .5 and abs(w['scores'][0]-w['scores'][1]) >= .15):
                    evidence.append((label, overlap*abs(w['scores'][0]-w['scores'][1])))
            labels = {label for label, _ in evidence}
            if len(labels) == 1: speaker = next(iter(labels))
            elif len(labels) > 1: speaker = None # a phrase may contain both voices
        # Untimed plain JSON cannot justify assigning the whole chunk to one speaker.
        if word.get('end') is None: speaker = None
        if turns and turns[-1]['speaker'] == speaker and start-turns[-1]['end'] <= .8:
            turns[-1]['text'] = re.sub(r'\s+([,.;:!?])', r'\1', turns[-1]['text']+' '+text)
            turns[-1]['end'] = end
        else:
            turns.append(dict(speaker=speaker, start=start, end=end, text=text))
        previous_end = end
    return turns
