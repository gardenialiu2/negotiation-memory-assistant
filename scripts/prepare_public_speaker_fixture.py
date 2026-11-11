"""Build a small speaker-routing fixture from Pyannote's public labeled speech.

Selects clean, non-overlapping turns from tutorial assets. This is an assembled
smoke test, not held-out classroom evaluation or a natural negotiation recording.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import wave

import httpx

BASE = 'https://raw.githubusercontent.com/pyannote/pyannote-audio/main/tutorials/assets/'


def build_fixture(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    source = {}
    with httpx.Client(timeout=45, follow_redirects=True) as client:
        for name in ('sample.wav', 'sample.rttm'):
            response = client.get(BASE + name)
            response.raise_for_status()
            (root/name).write_bytes(response.content)
            source[name] = {'url': BASE+name, 'sha256': hashlib.sha256(response.content).hexdigest()}
    with wave.open(str(root/'sample.wav'), 'rb') as reader:
        if (reader.getnchannels(), reader.getsampwidth(), reader.getframerate()) != (1, 2, 16000):
            raise ValueError('Public audio format changed; inspect the source before updating this fixture.')
        pcm = reader.readframes(reader.getnframes())
    annotations = []
    for line in (root/'sample.rttm').read_text().splitlines():
        fields = line.split()
        if fields and fields[0] == 'SPEAKER':
            start, duration = float(fields[3]), float(fields[4])
            annotations.append((start, start+duration, fields[7]))
    boundaries = sorted({t for a,b,_ in annotations for t in (a,b)})
    clean = []
    for a,b in zip(boundaries, boundaries[1:]):
        speakers = {label for start,end,label in annotations if start <= (a+b)/2 < end}
        if len(speakers) != 1:
            continue
        label = next(iter(speakers))
        if clean and clean[-1][2] == label and abs(clean[-1][1]-a) < 1e-6:
            clean[-1] = (clean[-1][0], b, label)
        else:
            clean.append((a,b,label))
    candidates = {}
    for a,b,label in clean:
        if b-a >= 0.9:
            candidates.setdefault(label, []).append((a+0.05,b-0.05))
    for label in candidates:
        candidates[label].sort(key=lambda s:s[1]-s[0],reverse=True)
    labels = [label for label,spans in candidates.items() if spans[0][1]-spans[0][0] >= 3 and len(spans)>1]
    if len(labels) < 2:
        raise ValueError('Public annotations changed: need two clean voices and separate test turns.')
    labels = labels[:2]
    parts = [(i,*candidates[label][0]) for i,label in enumerate(labels)]
    parts += [(i,*candidates[label][1]) for i,label in enumerate(labels)]
    fixture = root/'fixture'; (fixture/'voices').mkdir(parents=True)
    def write(path, data):
        with wave.open(str(path), 'wb') as writer:
            writer.setparams((1,2,16000,0,'NONE','not compressed'));writer.writeframes(data)
    def clip(a,b): return pcm[round(a*16000)*2:round(b*16000)*2]
    for i,(_,a,b) in enumerate(parts[:2]): write(fixture/'voices'/f'{i}.wav',clip(a,min(b,a+6)))
    combined=b'';turns=[]
    for speaker,a,b in parts:
        data=clip(a,b);start=len(combined)/32000;combined+=data
        turns.append(dict(speaker=speaker,start=start,end=len(combined)/32000,source_start=a,source_end=b))
        combined+=b'\0\0'*16000
    write(fixture/'conversation.wav',combined)
    (fixture/'fixture.json').write_text(json.dumps(dict(synthetic=False,assembled=True,sources=source,
        note=__doc__,turns=turns),indent=2))
    return fixture


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.output and args.output.exists(): parser.error('Output exists; choose a new directory.')
    if args.output:
        root=args.output
    else:
        Path('sessions').mkdir(exist_ok=True)
        root=Path(tempfile.mkdtemp(prefix='pyannote-public-',dir='sessions'))
    print('Prepared fixture:',build_fixture(root).resolve())


if __name__=='__main__': main()
