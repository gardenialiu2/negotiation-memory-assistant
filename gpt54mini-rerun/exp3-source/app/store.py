import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    temp.replace(path)


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def directory(self, sid):
        if not re.fullmatch(r'[a-f0-9]{32}', sid):
            raise FileNotFoundError('Unknown session')
        path = self.root / sid
        if not path.is_dir():
            raise FileNotFoundError('Unknown session')
        return path

    def create(self, participants, context, mode, model):
        sid = uuid.uuid4().hex
        folder = self.root / sid
        (folder / 'audio').mkdir(parents=True)
        state = dict(id=sid, participants=participants, context=context, mode=mode, model=model, created_at=now(), utterances=[], points=[], agreements=[], status='idle', last_error=None, processed_through=None, overrides={}, audio_segments=[])
        self.save(state)
        atomic(folder / 'session.json', {k:state[k] for k in ('id','participants','context','mode','model','created_at')})
        return state

    def read(self, sid):
        return json.loads((self.directory(sid) / 'state.json').read_text())

    def save(self, state):
        atomic(self.directory(state['id']) / 'state.json', state)

    def log(self, sid, name, record):
        with (self.directory(sid) / f'{name}.jsonl').open('a') as stream:
            stream.write(json.dumps({'time': now(), **record}, ensure_ascii=False) + '\n')

    def list(self):
        return [self.read(p.name) for p in sorted(self.root.iterdir()) if p.is_dir() and (p/'state.json').exists()]
