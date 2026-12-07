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
from app.provider import Provider
from e1_metadata import ledger_run_metadata
from app.main import validate_prediction, recover_response_citations, drop_invalid_links, close_settled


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


async def run_comparison(source, provider, output, *, single_call_baseline=False, continue_validation_failures=False):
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
                'source_session': source.get('id'), **ledger_run_metadata(provider),
                'postprocessing': 'live-validation-repair-and-settlement-closure',
                'validation_failure_policy': 'retain-last-valid-state-and-continue' if continue_validation_failures else 'abort-ledger-batch',
                'baseline_call_policy': 'one-model-call-per-checkpoint-no-model-repair' if single_call_baseline else 'one-primary-call-plus-one-bounded-model-repair',
                'conversation_id': source.get('transcript_id', source.get('id')),
                'human_corrections_used': False, 'checkpoint_turns': checkpoints,
                'warning': 'DEMO OUTPUT: not model evaluation' if provider.mode == 'demo' else None,
                'context': source.get('context', ''), 'participants': source['participants']}
    (output / 'run.json').write_text(json.dumps(metadata, indent=2))
    (output / 'transcript.json').write_text(json.dumps(utterances, indent=2))
    ledger = dict(context=source.get('context', ''), participants=source['participants'], utterances=[], points=[], agreements=[])
    results = {'ledger': [], 'baseline': []}
    baseline_failures = []
    ledger_failures = []
    processed_through = None
    def record_failure(system, utterance_id, error, attempts, raw, visible, repair_method):
        failure = {'checkpoint_id': f'turn-{len(visible["utterances"])}',
                   'through_utterance_id': utterance_id, 'error': str(error),
                   'model_calls': len(attempts), 'state_applied': False}
        (baseline_failures if system == 'baseline' else ledger_failures).append(failure)
        with (output / 'requests.jsonl').open('a') as handle:
            handle.write(json.dumps({'system': system, 'through': utterance_id,
                                     'raw': raw, 'attempts': attempts, 'input': visible,
                                     'repair_method': repair_method,
                                     'validation_failure': failure}) + '\n')
        (output / f'{system}_failures.json').write_text(json.dumps(
            baseline_failures if system == 'baseline' else ledger_failures, indent=2))
        return False
    async def update(current, system, utterance_id):
        # Match live analysis: unknown turns remain context, setup is excluded,
        # and the same repair, conservative recovery and closure steps are applied.
        visible = copy.deepcopy(current)
        visible['context_utterances'] = [u for u in current['utterances'] if not u.get('is_introduction', False)]
        visible['utterances'] = [u for u in visible['context_utterances'] if u['speaker'] in current['participants']]
        visible['final_review'] = False
        visible['overrides'] = {}
        if not visible['utterances']:
            return
        attempts = []
        raw = await provider.analyze(copy.deepcopy(visible))
        attempts.append(copy.deepcopy(raw))
        repair_method = 'none'
        try:
            applied = validate_prediction(raw, visible)
        except ValueError as invalid:
            if single_call_baseline and system == 'baseline':
                # Keep the baseline genuinely single-call. The same conservative
                # deterministic cleanup is allowed, but never a second model call.
                repair_method = 'deterministic-only'
            else:
                repair_method = 'bounded-model-repair-plus-deterministic-cleanup'
                repair = copy.deepcopy(visible)
                repair['validation_feedback'] = {
                    'error': str(invalid), 'rejected_output': raw,
                    'instruction': 'Return a complete corrected ledger. Use only actual supporting utterances; keep unsupported points unaddressed.'}
                raw = await provider.analyze(repair)
                attempts.append(copy.deepcopy(raw))
            conservative = recover_response_citations(copy.deepcopy(raw), visible)
            drop_invalid_links(conservative)
            try:
                applied = validate_prediction(conservative, visible)
            except ValueError as unrecoverable:
                if not ((single_call_baseline and system == 'baseline') or
                        (continue_validation_failures and system == 'ledger')):
                    raise
                return record_failure(system, utterance_id, unrecoverable, attempts, raw, visible, repair_method)
        try:
            close_settled(applied, visible['utterances'])
            applied = validate_prediction(applied, visible)
        except ValueError as unrecoverable:
            if not ((single_call_baseline and system == 'baseline') or
                    (continue_validation_failures and system == 'ledger')):
                raise
            return record_failure(system, utterance_id, unrecoverable, attempts, raw, visible, repair_method)
        current.update(applied)
        with (output / 'requests.jsonl').open('a') as handle:
            handle.write(json.dumps({'system': system, 'through': utterance_id,
                                    'raw': raw, 'attempts': attempts, 'applied_output': applied,
                                    'input': visible, 'repair_method': repair_method}) + '\n')
        return True
    for index, utterance in enumerate(utterances, 1):
        ledger['utterances'].append(copy.deepcopy(utterance))
        if await update(ledger, 'ledger', utterance['id']):
            processed_through = utterance['id']
        if index not in checkpoints:
            continue
        saved = snapshot(ledger, index)
        if continue_validation_failures:
            saved['update_succeeded'] = processed_through == utterance['id']
            saved['processed_through_utterance_id'] = processed_through
            saved['prior_failed_update_ids'] = [f['through_utterance_id'] for f in ledger_failures]
        results['ledger'].append(saved)
        baseline = dict(context=ledger['context'], participants=ledger['participants'],
                        utterances=copy.deepcopy(ledger['utterances']), points=[], agreements=[])
        if await update(baseline, 'baseline', utterance['id']):
            results['baseline'].append(snapshot(baseline, index))
        (output / 'baseline_failures.json').write_text(json.dumps(baseline_failures, indent=2))
        (output / 'ledger_failures.json').write_text(json.dumps(ledger_failures, indent=2))
        for system, values in results.items():
            (output / f'{system}_predictions.json').write_text(json.dumps(values, indent=2))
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
