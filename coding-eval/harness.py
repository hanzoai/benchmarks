"""Deterministic synthetic coding fixtures; no model calls or credential access."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import random
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
SUITE = 'coding-eval-v1'
SEED = 8128
SPLIT = 'synthetic-public'
FIXTURES = ROOT / 'fixtures.json'


def canonical(value):
    # Local reproducibility digest only; SDK canonicalize is used for wire plans.
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                      allow_nan=False).encode('ascii')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')


def git(*args):
    try:
        return subprocess.run(['git', '-C', str(REPO), *args], check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None


def provenance():
    commit = git('rev-parse', 'HEAD')
    status = git('status', '--porcelain', '-z') if commit else None
    dirty = bool(status) if status is not None else None
    return {'commit': commit.decode().strip() if commit else None, 'dirty': dirty,
            'runtime': platform.python_version(), 'implementation': platform.python_implementation(),
            'os': platform.system(), 'machine': platform.machine(), 'device': 'cpu',
            'dtype': 'python-int/str/list', 'cpu_cores': os.cpu_count(),
            'harness_sha256': sha(Path(__file__).read_bytes())}


def load_fixtures():
    payload = json.loads(FIXTURES.read_text(encoding='utf-8'))
    if payload['suite'] != SUITE or payload['seed'] != SEED or payload['split'] != SPLIT:
        raise ValueError('fixture identity changed; version the suite')
    items = payload['items']
    ids = [item['id'] for item in items]
    if not items or len(ids) != len(set(ids)):
        raise ValueError('empty suite or duplicate fixture IDs')
    return payload


def reference(task, args):
    if task == 'dedup':
        return list(dict.fromkeys(args[0]))
    if task == 'clamp':
        return max(args[1], min(args[0], args[2]))
    if task == 'normalize':
        return ' '.join(args[0].split()).lower()
    if task == 'prefix_sums':
        total = 0
        out = []
        for x in args[0]:
            total += x
            out.append(total)
        return out
    raise ValueError('unknown task: ' + task)


def negative(task, args):
    # Deliberately imperfect local control; never presented as an AI model.
    if task == 'dedup':
        return sorted(set(args[0]))
    if task == 'clamp':
        return args[0]
    if task == 'normalize':
        return args[0].lower()
    if task == 'prefix_sums':
        return args[0]
    raise ValueError('unknown task: ' + task)


CANDIDATES = {'reference': reference, 'negative-control': negative}


def wilson(success, n):
    if n == 0:
        return None
    z = 1.959963984540054
    p = success / n
    denom = 1 + z*z/n
    center = (p + z*z/(2*n))/denom
    half = z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))/denom
    return [max(0., center-half), min(1., center+half)]


def evaluate(candidate, *, max_cases=None, evaluator=None):
    if candidate not in CANDIDATES:
        raise ValueError('unknown candidate')
    payload = load_fixtures()
    items = sorted(payload['items'], key=lambda item: item['id'])
    random.Random(SEED).shuffle(items)
    n = len(items)
    budget = n if max_cases is None else max_cases
    if not 0 <= budget <= n:
        raise ValueError('case budget must be between 0 and suite size')
    settings = {'seed': SEED, 'split': SPLIT, 'max_cases': budget,
                'attempts_per_case': 1, 'network': False, 'model_calls': 0,
                'scorer': 'strict-json-type-and-value-v1'}
    started = now()
    attempts = []
    fn = evaluator or CANDIDATES[candidate]
    for item in items[:budget]:
        row = {'id': item['id'], 'task': item['task'], 'args': item['args'],
               'expected': item['expected']}
        try:
            # Deep copy so a candidate cannot mutate the frozen fixture.
            actual = fn(item['task'], json.loads(json.dumps(item['args'])))
            matched = canonical(actual) == canonical(item['expected'])
            row.update(actual=actual, score=int(matched), status='scored')
        except Exception as exc:
            row.update(actual=None, score=0, status='faulted', error_type=type(exc).__name__)
        attempts.append(row)
    correct = sum(row['score'] for row in attempts)
    answered = sum(row['status'] == 'scored' for row in attempts)
    faulted = len(attempts) - answered
    state = 'faulted' if faulted else ('complete' if len(attempts) == n else 'partial')
    # Faults count against attempted accuracy; coverage is separate. No score for no attempts.
    metrics = {'accuracy_attempted': correct / len(attempts) if attempts else None,
               'accuracy_ci95_wilson': wilson(correct, len(attempts)),
               'coverage': answered / n, 'correct': correct, 'answered': answered,
               'attempted': len(attempts), 'questions': n, 'faulted': faulted}
    evidence = {'suite': SUITE, 'split': SPLIT, 'fixture_sha256': sha(canonical(payload)),
                'candidate': candidate, 'candidate_sha256': sha(Path(__file__).read_bytes()),
                'settings': settings, 'attempts': attempts, 'status': state, 'metrics': metrics,
                'negative_results': [row['id'] for row in attempts if row['score'] == 0]}
    return {'kind': 'local-fixture-measurement', 'evidence': evidence,
            'evidence_sha256': sha(canonical(evidence)), 'environment': provenance(),
            'started': started, 'ended': now(), 'run_id': f'{SUITE}-{candidate}-{uuid.uuid4().hex}',
            'limitations': ['Synthetic fixtures, not model performance.',
                            'Wilson interval is descriptive for the finite fixture set, not population inference.']}


def compare(a, b):
    x, y = a['evidence'], b['evidence']
    for field in ('suite', 'split', 'fixture_sha256', 'settings'):
        if x[field] != y[field]:
            raise ValueError('unmatched comparison: ' + field)
    if [r['id'] for r in x['attempts']] != [r['id'] for r in y['attempts']]:
        raise ValueError('unmatched attempts')
    if x['status'] != 'complete' or y['status'] != 'complete':
        raise ValueError('compare only complete runs')
    return y['metrics']['accuracy_attempted'] - x['metrics']['accuracy_attempted']


def sdk_plan(receipt):
    """Construct native SDK wire records offline; no Research client or write."""
    from hanzo_research import Benchmark, Run, Split, capture, canonicalize, digest

    e = receipt['evidence']
    m = e['metrics']
    if sha(canonical(e)) != receipt['evidence_sha256']:
        raise ValueError('receipt digest mismatch')
    p = capture(repo=str(REPO), device='cpu', dtype='python-int/str/list', gpu=False)
    # Never export local paths, remotes, hostnames, or account identities.
    p.repo, p.remote, p.host = '', '', ''
    p.branch = ''
    if not p.commit:
        p.commit, p.dirty, p.diff = 'unknown', True, 'unknown'
    bench = Benchmark(id=SUITE, title='Synthetic coding evaluation fixtures', version='1',
                      dataset=e['fixture_sha256'], splits=[Split(SPLIT, m['questions'],
                      'Fixed synthetic cases, seed 8128')], metric='accuracy_attempted',
                      metrics=['accuracy_attempted', 'coverage'],
                      notes='Local Python controls, not model measurements.')
    run = Run(id=receipt['run_id'], benchmark=bench.id, split=SPLIT,
              system='local-' + e['candidate'], version=e['candidate_sha256'],
              baseline=e['candidate'] == 'reference', dataset_digest=e['fixture_sha256'],
              prompt_digest=digest(e['settings']), questions=m['questions'], answered=m['answered'],
              when=receipt['started'], ended=receipt['ended'],
              notes=canonical(e).decode('ascii'))
    if m['accuracy_attempted'] is not None:
        lo, hi = m['accuracy_ci95_wilson']
        run.put('all', 'accuracy_attempted', m['accuracy_attempted'], n=m['attempted'],
                of=m['questions'], lo=lo, hi=hi)
    run.put('all', 'coverage', m['coverage'], n=m['answered'], of=m['questions'])
    p.apply(run)
    plan = {'benchmarks': [bench.dump()], 'runs': [run.dump()]}
    # Digest using SDK canonicalization; no custom wire endpoints.
    canonicalize(plan)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', choices=CANDIDATES, default='reference')
    parser.add_argument('--max-cases', type=int)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--sdk-plan', type=Path, help='Optional offline SDK wire plan; never uploads')
    args = parser.parse_args()
    receipt = evaluate(args.candidate, max_cases=args.max_cases)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    if args.sdk_plan:
        plan = sdk_plan(receipt)
        args.sdk_plan.parent.mkdir(parents=True, exist_ok=True)
        args.sdk_plan.write_text(json.dumps(plan, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    print(f"{receipt['evidence']['status']}: {receipt['evidence']['metrics']}")
    return 0 if receipt['evidence']['status'] == 'complete' else 1


if __name__ == '__main__':
    sys.exit(main())
