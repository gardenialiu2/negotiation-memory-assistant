"""Unscored ledger-vs-one-shot comparison on CaSiNo dialogues (no gold labels needed).

Usage: python scripts/run_casino_comparison.py path/to/casino.json OUTPUT_DIR 2 3 4

Reuses scripts/seed_demo.py's text conversion (emoji removed, Submit/Accept-Deal written out as turns,
private priorities never sent) and scripts/run_comparison.py's prefix-safe ledger/baseline runner.
Refuses the team's reserved held-out/calibration dialogues. Output is development data, not accuracy.
"""
import asyncio
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from seed_demo import RESERVED, NAMES, CONTEXT, transcript
from run_comparison import run_comparison
from app.provider import Provider


def source_for(dialogue):
    utterances = []
    for i, line in enumerate(transcript(dialogue).split('\n'), 1):
        speaker, text = line.split(': ', 1)
        utterances.append({'id': f'u{i}', 'speaker': speaker, 'text': text, 'start_ms': i * 1000, 'end_ms': i * 1000 + 900})
    return {'id': f"casino-{dialogue['dialogue_id']}", 'participants': list(NAMES.values()),
            'context': CONTEXT.format(id=dialogue['dialogue_id']), 'utterances': utterances}


def main(dataset, out, ids):
    ids = [int(i) for i in ids]
    if blocked := RESERVED.intersection(ids):
        sys.exit(f'Refusing reserved evaluation dialogues: {sorted(blocked)}')
    dialogues = {d['dialogue_id']: d for d in json.load(open(dataset, encoding='utf-8'))}
    provider = Provider()
    if provider.mode == 'demo':
        sys.exit('Live HUIT configuration required.')
    out = Path(out)
    for did in ids:
        src = source_for(dialogues[did])
        print(f'dialogue {did}: {len(src["utterances"])} turns', flush=True)
        try:
            asyncio.run(run_comparison(src, provider, out / f'casino-{did}'))
        except Exception as exc:
            print(f'dialogue {did} FAILED: {type(exc).__name__}: {exc}', flush=True)


if __name__ == '__main__':
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
