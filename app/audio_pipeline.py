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
        self.model_lock = threading.Lock()
        # Local inference is bounded across groups and never blocks the event loop.
        self.local_slots = asyncio.Semaphore(1)

    def _local_spans(self, rate, pcm):
        with self.model_lock:
            import torch
            from pyannote.audio import Pipeline
            if self.pipeline is None:
                try:
                    self.pipeline = Pipeline.from_pretrained(
                        os.getenv('PYANNOTE_MODEL_PATH') or 'pyannote/speaker-diarization-community-1',
                        token=os.getenv('HF_TOKEN'))
                except Exception:
                    raise ValueError('Cannot load Pyannote. Check model access, HF_TOKEN and the local installation.') from None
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
        rate, pcm, durations, prefix = reference_audio(folder, path)
        async with self.local_slots:
            spans = await asyncio.to_thread(self._local_spans, rate, pcm)
        spans = current_spans(spans, durations, prefix)
        turns = []
        for i, span in enumerate(spans):
            start = int((prefix + span['start']) * rate) * 2
            end = int((prefix + span['end']) * rate) * 2
            # Do not overwrite original recordings; derived clips stay in the export.
            clip = path.parent / f'{path.stem}_turn_{i}.wav'
            clip.write_bytes(wav_bytes(rate, pcm[start:end]))
            text = await self.provider.transcribe(clip)
            if text.strip():
                turns.append({**span, 'text': text.strip()})
        return turns
