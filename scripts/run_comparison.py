"""Generate prefix-safe ledger and direct-baseline predictions; no gold access."""
import argparse
import asyncio
import copy
import json
import math
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dotenv import load_dotenv
load_dotenv()
from app.provider import Provider, PROMPT_VERSION
sys.path.insert(0, str(Path(__file__).parent))
from ledger_runner import analyze_with_repair


def checkpoint_indices(n):
    if n < 1:
        raise ValueError('Transcript must contain at least one utterance')
    return sorted({math.ceil(n / 3), math.ceil(2 * n / 3), n})


def snapshot(state, boundary):
    points = copy.deepcopy(state['points'])
    for point in points:
        point['response_evidence_ids'] = point.pop('response_ids', [])
    return {'checkpoint_id': f'turn-{boundary}',
            'through_utterance_id': state['utterances'][-1]['id'],
            'points': points,
            'agreements': [copy.deepcopy(a) for a in state['agreements'] if a['status'] == 'current']}


async def run_comparison(source, provider, output):
    if isinstance(source, list):
        names = list(dict.fromkeys(u['speaker'] for u in source))
        source = {'participants': names, 'utterances': source}
    utterances = source['utterances'] if 'utterances' in source else source['transcript']
    ids = [u['id'] for u in utterances]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate utterance IDs')
    checkpoints = checkpoint_indices(len(utterances))
    output.mkdir(parents=True, exist_ok=False)
    metadata = {'run_id': output.name, 'created_at': datetime.now(timezone.utc).isoformat(),
                'source_session': source.get('id'), 'model': provider.model,
                'mode': provider.mode, 'prompt_version': PROMPT_VERSION,
                'human_corrections_used': False, 'checkpoint_turns': checkpoints,
                'warning': 'DEMO OUTPUT: not model evaluation' if provider.mode == 'demo' else None,
                'context': source.get('context', ''), 'participants': source['participants']}
    (output / 'run.json').write_text(json.dumps(metadata, indent=2))
    (output / 'transcript.json').write_text(json.dumps(utterances, indent=2))
    ledger = dict(context=source.get('context', ''), participants=source['participants'], utterances=[], points=[], agreements=[])
    results = {'ledger': [], 'baseline': []}
    for index, utterance in enumerate(utterances, 1):
        ledger['utterances'].append(copy.deepcopy(utterance))
        raw = await analyze_with_repair(provider, ledger, drop_links=False)
        ledger.update(raw)
        with (output / 'requests.jsonl').open('a') as handle:
            handle.write(json.dumps({'system': 'ledger', 'through': utterance['id'], 'raw': raw}) + '\n')
        if index not in checkpoints:
            continue
        results['ledger'].append(snapshot(ledger, index))
        baseline = dict(context=ledger['context'], participants=ledger['participants'],
                        utterances=copy.deepcopy(ledger['utterances']), points=[], agreements=[])
        raw = await analyze_with_repair(provider, baseline, drop_links=False)
        baseline.update(raw)
        results['baseline'].append(snapshot(baseline, index))
        for system, values in results.items():
            (output / f'{system}_predictions.json').write_text(json.dumps(values, indent=2))
        with (output / 'requests.jsonl').open('a') as handle:
            handle.write(json.dumps({'system': 'baseline', 'through': utterance['id'], 'raw': raw}) + '\n')
    template = [{'checkpoint_id': s['checkpoint_id'], 'through_utterance_id': s['through_utterance_id'],
                 'points': [], 'agreements': []} for s in results['ledger']]
    (output / 'gold_template.json').write_text(json.dumps(template, indent=2))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='Session state.json or synthetic source JSON')
    parser.add_argument('--output', type=Path, default=None, help='New output directory; never overwritten')
    parser.add_argument('--allow-demo', action='store_true')
    args = parser.parse_args()
    provider = Provider()
    if provider.mode == 'demo' and not args.allow_demo:
        parser.error('Live HUIT configuration required; --allow-demo is only for testing the pipeline.')
    output = args.output or Path('sessions') / ('comparison-' + uuid.uuid4().hex)
    asyncio.run(run_comparison(json.loads(args.source.read_text()), provider, output))
    print(f'Saved comparison to {output}')


if __name__ == '__main__':
    main()
