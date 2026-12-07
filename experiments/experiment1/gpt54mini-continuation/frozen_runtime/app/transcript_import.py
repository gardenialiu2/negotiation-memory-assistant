"""Parse explicit two-person transcripts without guessing speaker identities."""
import json
import re

MAX_BYTES = 1024 * 1024
MAX_TURNS = 1000


def parse_transcript(content, participants):
    if len(content.encode('utf-8')) > MAX_BYTES:
        raise ValueError('Transcript must be under 1 MB.')
    content = content.lstrip('\ufeff').strip()
    if not content:
        raise ValueError('Paste or upload a transcript first.')
    turns = []
    if content.startswith(('[', '{')) and not re.match(r'\[u\d+\]', content):
        try:
            data = json.loads(content)
        except ValueError:
            raise ValueError('Invalid JSON transcript.') from None
        rows = data.get('utterances') if isinstance(data, dict) else data
        if not isinstance(rows, list):
            raise ValueError('JSON must be a list of turns or an object with an utterances list.')
        for index, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                raise ValueError(f'Turn {index} must be an object.')
            turns.append({k: row[k] for k in ('speaker', 'text', 'start_ms', 'end_ms', 'is_introduction') if k in row})
    else:
        labels = '|'.join(re.escape(name) for name in sorted(set(participants) | {'Unknown speaker'}, key=len, reverse=True))
        header = re.compile(rf'^(?:\[u\d+\]\s*)?(?P<speaker>{labels})(?:\s+\((?P<seconds>\d+(?:\.\d+)?)s\))?(?:\s+\[(?P<introduction>voice introduction)\])?\s*:\s*(?P<text>.*)$')
        for number, line in enumerate(content.splitlines(), 1):
            if not line.strip():
                continue
            match = header.match(line.strip())
            if match:
                turn = dict(speaker=match['speaker'], text=match['text'])
                if match['introduction']:
                    turn['is_introduction'] = True
                if match['seconds'] is not None:
                    turn['start_ms'] = turn['end_ms'] = round(float(match['seconds']) * 1000)
                turns.append(turn)
            elif line[:1].isspace() and turns:
                turns[-1]['text'] += '\n' + line.strip()
            else:
                raise ValueError(f'Line {number}: start each turn with a participant name and colon. Indent continuation lines.')
    if not 1 <= len(turns) <= MAX_TURNS:
        raise ValueError(f'Provide between 1 and {MAX_TURNS} turns.')
    previous = 0
    for index, turn in enumerate(turns, 1):
        if turn.get('speaker') not in participants and turn.get('speaker') != 'Unknown speaker':
            raise ValueError(f'Turn {index}: speaker must match a participant name or the Unknown speaker placeholder.')
        if not isinstance(turn.get('text'), str) or not turn['text'].strip():
            raise ValueError(f'Turn {index}: text cannot be empty.')
        if 'is_introduction' in turn and type(turn['is_introduction']) is not bool:
            raise ValueError(f'Turn {index}: is_introduction must be true or false.')
        turn['text'] = turn['text'].strip()
        # Untimed text keeps zero timestamps rather than invented speech durations.
        for key in ('start_ms', 'end_ms'):
            turn.setdefault(key, turn.get('start_ms', 0))
            if type(turn[key]) is not int or not 0 <= turn[key] <= 2**53 - 1:
                raise ValueError(f'Turn {index}: timestamps must be nonnegative integer milliseconds.')
        if turn['end_ms'] < turn['start_ms'] or turn['start_ms'] < previous:
            raise ValueError(f'Turn {index}: timestamps must be ordered and end at or after the start.')
        previous = turn['start_ms']
    return turns
