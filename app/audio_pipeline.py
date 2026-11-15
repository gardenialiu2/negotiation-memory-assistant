"""Pyannote speaker detection with HUIT transcription.

Each request includes session-specific opening references to anchor arbitrary
cluster labels. Only the original conversation audio becomes transcript evidence.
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


def readiness(kind):
    if kind == 'manual':
        return None
    if kind == 'local_huit':
        try:
            installed = bool(importlib.util.find_spec('torch') and importlib.util.find_spec('pyannote.audio'))
        except (ModuleNotFoundError, ValueError):
            installed = False
        if not installed:
            return 'Install requirements-diarization.txt on the server.'
        if not (os.getenv('HF_TOKEN') or os.getenv('PYANNOTE_MODEL_PATH')):
            return 'Download the Pyannote model, or accept its Hugging Face conditions and set HF_TOKEN.'
        if not all(os.getenv(k) for k in ('HUIT_API_KEY', 'HUIT_TRANSCRIPTION_MODEL')):
            return 'Configure HUIT_API_KEY and HUIT_TRANSCRIPTION_MODEL.'
        return None
    return 'Unknown audio pipeline.'


def read_wav(path):
    try:
        with wave.open(str(path), 'rb') as reader:
            if reader.getnchannels() != 1 or reader.getsampwidth() != 2 or reader.getcomptype() != 'NONE':
                raise ValueError('Use mono 16-bit PCM WAV audio.')
            rate = reader.getframerate()
            data = reader.readframes(reader.getnframes())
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

    async def transcribe(self, kind, folder, path):
        if kind != 'local_huit':
            raise ValueError('Unknown automatic audio pipeline.')
        problem = readiness(kind)
        if problem:
            raise ValueError(problem)
        if not all((folder/'voices'/f'{i}.wav').is_file() for i in range(2)):
            raise ValueError('Both opening introductions must finish saving before automatic transcription can start.')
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
