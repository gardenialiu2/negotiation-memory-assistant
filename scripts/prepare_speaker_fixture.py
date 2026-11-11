"""Create an explicitly synthetic two-voice smoke fixture using macOS speech.

No HUIT calls. This fixture checks wiring and clear voice separation, not natural
speech/noise/overlap robustness. Output belongs in ignored sessions/ by default.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave


def read_generated_speech(path, *, introduction=False):
    with wave.open(str(path), 'rb') as reader:
        if (reader.getnchannels(), reader.getsampwidth(), reader.getframerate()) != (1, 2, 16000):
            raise ValueError('Speech synthesis produced an unsupported audio format.')
        frames = reader.readframes(reader.getnframes())
        seconds = len(frames)/32000
    if not any(frames) or seconds < (3 if introduction else 0.25):
        raise ValueError('macOS speech synthesis produced empty, silent or too-short audio. Run this in normal Terminal with installed voices, or provide a real labeled recording.')
    if introduction and seconds > 10:
        raise ValueError('Synthetic introduction exceeds 10 seconds. Use a faster installed voice.')
    return frames


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('sessions/pyannote-smoke'))
    parser.add_argument('--voice-a', default='Samantha')
    parser.add_argument('--voice-b', default='Daniel')
    args = parser.parse_args()
    if not shutil.which('say') or not shutil.which('afconvert'):
        parser.error('macOS say and afconvert are required, or supply a labeled fixture manually.')
    root = args.output.resolve()
    if root.exists():
        parser.error('Output already exists; choose a new directory to preserve earlier results.')
    voices = [args.voice_a, args.voice_b]
    sentences = [
        (0, 'My name is Alex. I am the mayor, responsible for housing and city services.'),
        (1, 'My name is Jordan. I represent the border authority and coordinate security.'),
        (0, 'We need temporary accommodation for the seasonal workers arriving this week.'),
        (1, 'We can provide staff, but we need accurate counts at each location.'),
        (1, 'Would your volunteers send us an updated count each evening?'),
        (0, 'Yes. We will coordinate volunteers and send the counts every evening.'),
    ]
    with tempfile.TemporaryDirectory(prefix='speaker-fixture-') as scratch:
        recordings = []
        for index, (speaker, text) in enumerate(sentences):
            aiff = Path(scratch)/f'{index}.aiff'; wav = Path(scratch)/f'{index}.wav'
            subprocess.run(['say', '-v', voices[speaker], '-r', '150', '-o', str(aiff), text], check=True, timeout=30)
            subprocess.run(['afconvert', '-f', 'WAVE', '-d', 'LEI16@16000', '-c', '1', str(aiff), str(wav)], check=True, timeout=30)
            recordings.append(read_generated_speech(wav, introduction=index < 2))
        root.mkdir(parents=True)
        (root/'voices').mkdir()
        def write(path, pcm):
            with wave.open(str(path), 'wb') as writer:
                writer.setparams((1, 2, 16000, 0, 'NONE', 'not compressed')); writer.writeframes(pcm)
        for index in range(2):
            write(root/'voices'/f'{index}.wav', recordings[index])
        # Original introductions are included in the conversation, not just references.
        pcm = b''; expected = []
        for (speaker, text), recording in zip(sentences, recordings):
            start = len(pcm)/32000; pcm += recording
            expected.append(dict(speaker=speaker, start=start, end=len(pcm)/32000, text=text))
            pcm += b'\0\0'*16000
        write(root/'conversation.wav', pcm)
        (root/'fixture.json').write_text(json.dumps(dict(
            synthetic=True, voices=voices, turns=expected,
            note='macOS synthetic voices; not independent human speech evaluation'), indent=2))
    print(f'Created synthetic fixture: {root}')


if __name__ == '__main__':
    main()
