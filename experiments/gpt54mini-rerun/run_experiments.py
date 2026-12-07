#!/usr/bin/env python3
"""Launch frozen E2/E3 runners; never load or run CaSiNo data."""
import argparse
import collections
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parents[1]
MODEL = 'gpt-5.4-mini'


def verify():
    manifest = json.loads((ROOT / 'manifest.json').read_text())
    for item in manifest['files']:
        data = (ROOT / item['path']).read_bytes()
        actual = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
        if actual != item['git_blob']:
            raise RuntimeError('Frozen source mismatch: ' + item['path'])
    spec = json.loads((ROOT / 'exp2-source/examples/experiment2/cases.json').read_text())
    assert len(spec['cases']) == 12
    for name, count in [('behavior_cases.json', 15), ('behavior_cases_long.json', 6)]:
        cases = json.loads((ROOT / 'exp3-source/examples' / name).read_text())
        assert len(cases) == count
        assert len({c['id'] for c in cases}) == count
    # Import each frozen app in a separate process to prevent helper cross-contamination.
    for source in ('exp2-source', 'exp3-source'):
        env = dict(os.environ, APP_MODE='demo', APP_PASSWORD='', PYTHONDONTWRITEBYTECODE='1')
        subprocess.run([sys.executable, '-c',
                        'from app.provider import PROMPT_VERSION; from fastapi.testclient import TestClient; '
                        'from app.main import create_app; assert PROMPT_VERSION == "ledger-v8"; '
                        'import tempfile; '
                        't=tempfile.TemporaryDirectory(); '
                        'c=TestClient(create_app(data_dir=t.name)); '
                        'r=c.post("/api/sessions",json={"participants":["Alex","Jordan"]}); '
                        'assert r.status_code == 200, r.status_code; '
                        'print("Frozen app import and session creation passed (no model call)")'],
                       cwd=ROOT / source, env=env, check=True)
    print('Verified 54 pinned files, 12 E2 cases, and 15 + 6 E3 cases. No model calls made.', flush=True)


def jobs():
    for rep in range(1, 4):
        yield f'exp2-rep{rep}', 'exp2-source', [
            'scripts/run_error_recovery.py', 'examples/experiment2/cases.json',
            '--repeat', '1', '--first-repeat', str(rep)], rep, 12
        for label, fixture, count in [('short', 'behavior_cases.json', 15),
                                      ('long', 'behavior_cases_long.json', 6)]:
            yield f'exp3-{label}-rep{rep}', 'exp3-source', [
                'scripts/run_behavior_cases.py', '--cases', 'examples/' + fixture,
                '--system', 'both'], rep, count


def validate_result(out, name, rep, count):
    meta = json.loads((out / 'run.json').read_text())
    assert meta['model'] == MODEL and meta['prompt_version'] == 'ledger-v8'
    assert meta['human_corrections_used'] is False and meta['mode'] == 'live'
    if name.startswith('exp2'):
        assert meta['ascii_names'] is False
        rows = json.loads((out / f'results_repeat{rep}.json').read_text())
        assert len(rows) == count and len({r['case'] for r in rows}) == count
        assert (out / f'recovery_table_repeat{rep}.md').exists()
    else:
        assert meta['system'] == 'both' and meta['final_review'] is False
        for system in ('ledger', 'baseline'):
            rows = list((out / system).glob('*.json'))
            assert len(rows) == count
            assert (out / system / 'behavior_table.md').exists()
        assert (out / 'comparison.md').exists()


def summarize():
    exp2, exp3 = [], []
    completed = []
    for name, source, args, rep, count in jobs():
        out = ROOT / 'results' / name
        if not (out / 'COMPLETE.json').exists():
            continue
        validate_result(out, name, rep, count)
        completed.append(name)
        if name.startswith('exp2'):
            exp2.extend(json.loads((out / f'results_repeat{rep}.json').read_text()))
        else:
            for system in ('ledger', 'baseline'):
                rows = [json.loads(p.read_text()) for p in (out / system).glob('*.json')]
                exp3.append({'job': name, 'system': system, 'n': len(rows),
                             'auto_pass': sum(not r['auto_fails'] for r in rows)})
    planted = [r for r in exp2 if r['type'] != 'retention_control']
    controls = [r for r in exp2 if r['type'] == 'retention_control']
    groups = {}
    for correction in ('explicit', 'indirect', 'all'):
        rows = [r for r in planted if r['status'] == 'ok' and
                (correction == 'all' or r['correction'] == correction)]
        groups[correction] = {
            'scoreable': len(rows),
            'before_correction': sum(r['recovered_before_correction'] for r in rows),
            'first_update': sum(r['first_update_recovery'] for r in rows),
            'by_end': sum(r['recovered_by_end'] for r in rows),
            'recurred': sum(bool(r['recurrence_at_update']) for r in rows)}
    report = {'model': MODEL, 'prompt_version': 'ledger-v8',
              'completed_jobs': completed, 'all_jobs_completed': len(completed) == 9,
              'human_review': 'pending', 'exp2_planted_attempt_statuses': dict(collections.Counter(r['status'] for r in planted)),
              'exp2_groups_agreement_level_upper_bound': groups,
              'exp2_controls': {'attempts': len(controls),
                 'kept_every_update': sum(r.get('tracked_current_every_update', False) for r in controls if r['status'] == 'ok'),
                 'fallback_injected': sum(r.get('fallback_injected', False) for r in controls),
                 'errored_updates': sum(len(r.get('errored_updates', [])) for r in controls)},
              'exp3_auto_scores': exp3}
    (ROOT / 'results').mkdir(exist_ok=True)
    (ROOT / 'results/summary.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


def launch(credentials):
    from dotenv import dotenv_values
    values = dotenv_values(credentials)
    key = values.get('HUIT_API_KEY') or os.getenv('HUIT_API_KEY')
    if not key:
        raise RuntimeError('HUIT_API_KEY is missing; no model calls started.')
    url = values.get('HUIT_RESPONSES_URL') or os.getenv('HUIT_RESPONSES_URL') or 'https://apis.huit.harvard.edu/ais-openai-direct/v2/responses'
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise RuntimeError('Expected an HTTPS API endpoint without credentials or query parameters.')
    try:
        socket.getaddrinfo(parsed.hostname, parsed.port or 443)
    except OSError:
        raise RuntimeError('Cannot resolve the HUIT API hostname here. No model calls started. Run this launcher in a network-enabled terminal.') from None
    env = dict(os.environ, HUIT_API_KEY=key, HUIT_RESPONSES_URL=url,
               APP_MODE='live', HUIT_MODEL=MODEL, APP_PASSWORD='',
               GIT_CEILING_DIRECTORIES=str(ROOT), PYTHONUNBUFFERED='1', PYTHONDONTWRITEBYTECODE='1')
    # This lock prevents accidental concurrent duplicate runs; errors leave all outputs intact.
    lock = ROOT / '.running'
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.write(fd, str(os.getpid()).encode()); os.close(fd)
    try:
        (ROOT / 'results').mkdir(exist_ok=True)
        (ROOT / 'results/runtime.json').write_text(json.dumps({
            'python': sys.version, 'model': MODEL, 'prompt_version': 'ledger-v8',
            'packages': {name: importlib.metadata.version(name) for name in
                         ('fastapi', 'starlette', 'pydantic', 'httpx', 'python-dotenv')},
            'source_commits': json.loads((ROOT / 'manifest.json').read_text())['source_commits']
        }, indent=2) + '\n')
        for name, source, args, rep, count in jobs():
            out = ROOT / 'results' / name
            if (out / 'COMPLETE.json').exists():
                validate_result(out, name, rep, count)
                print('Already complete:', name, flush=True)
                continue
            if out.exists():
                raise RuntimeError('Partial output exists for ' + name + '. Stopping rather than silently repeating any cases. Review its log before resuming.')
            print('Starting', name, flush=True)
            log = ROOT / 'results' / (name + '.log')
            with log.open('x') as stream:
                proc = subprocess.Popen([sys.executable, *args, '--output', str(out)],
                                        cwd=ROOT / source, env=env, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True)
                try:
                    for line in proc.stdout:
                        clean = line.replace(key, '[REDACTED]')
                        stream.write(clean); stream.flush()
                        print(clean, end='', flush=True)
                    rc = proc.wait()
                except BaseException:
                    proc.terminate(); proc.wait(); raise
            if rc:
                raise RuntimeError(name + ' stopped; see its saved log. Completed jobs will be preserved.')
            validate_result(out, name, rep, count)
            (out / 'COMPLETE.json').write_text(json.dumps({
                'model': MODEL, 'prompt_version': 'ledger-v8', 'source_commit':
                json.loads((ROOT / 'manifest.json').read_text())['source_commits']['exp2' if name.startswith('exp2') else 'exp3'],
                'human_review': 'pending'}, indent=2) + '\n')
            summarize()
    finally:
        lock.unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', help='Launch the nine authorized live subruns.')
    parser.add_argument('--summarize', action='store_true')
    parser.add_argument('--credentials', type=Path, default=WORKSPACE / 'negotiation-memory-assistant/.env')
    args = parser.parse_args()
    if args.summarize:
        summarize()
    else:
        verify()
        if args.run:
            try:
                launch(args.credentials)
            except (RuntimeError, FileExistsError) as exc:
                print(str(exc), file=sys.stderr)
                sys.exit(1)
