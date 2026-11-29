#!/usr/bin/env python3
"""Read-only independent audit of the fixed PCR-005 archive; aggregate stdout.

Uses no project analysis modules, performs no bootstrap and writes no files.
Redirect stdout to independent-audit.json to retain the aggregate receipt.
"""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import platform
import shlex
import sys


def require(condition, description):
    if not condition:
        raise ValueError(description)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', required=True, type=Path)
    parser.add_argument('--evidence', required=True, type=Path)
    parser.add_argument('--protocol', required=True, type=Path)
    args = parser.parse_args()
    runtime, evidence, protocol = (p.resolve() for p in
                                   (args.runtime, args.evidence, args.protocol))
    archive = runtime / 'inputs/lockeddesign-1.0.0.csv'
    raw = archive.read_bytes()
    archive_hash = hashlib.sha256(raw).hexdigest()
    require(len(raw) == 1039675, 'Archive byte count')
    require(archive_hash == 'e8d326a068dcebced14ca727869d1323405b37da26020e913b6c4ac0370a14cd',
            'Archive SHA-256')
    reader = csv.reader(io.StringIO(raw.decode('utf-8'), newline=''))
    header = next(reader)
    needed = ('param_counter', 'seed', 'ss', 'algo', 'turner_design', 'turner_ddg')
    require(all(header.count(k) == 1 for k in needed), 'Unique required headers')
    positions = {k: header.index(k) for k in needed}
    length_columns = [i for i, name in enumerate(header) if name == 'n']
    require(len(length_columns) == 2, 'Two length columns')
    pairs = defaultdict(dict)
    rows_by_method = Counter()
    boundaries = {m: Counter({'negative_5': 0, 'positive_5': 0, 'ties': 0, 'other': 0})
                  for m in ('locked2C', 'rndC')}
    row_count = 0
    for row in reader:
        row_count += 1
        require(len(row) == len(header), 'Row width')
        target = row[positions['ss']]
        require(all(int(row[i]) == len(target) for i in length_columns), 'Target length')
        balance = 0
        for character in target:
            require(character in '.()', 'Dot-bracket alphabet')
            balance += (character == '(') - (character == ')')
            require(balance >= 0, 'Dot-bracket prefix balance')
        require(balance == 0, 'Dot-bracket final balance')
        key = row[positions['param_counter']], row[positions['seed']]
        method = row[positions['algo']]
        require(all(key), 'Nonempty pair identity')
        require(method in boundaries and method not in pairs[key], 'Method identity/uniqueness')
        require(row[positions['turner_design']] in ('0', '1'), 'Binary outcome')
        outcome = int(row[positions['turner_design']])
        gap = Decimal(row[positions['turner_ddg']])
        require(gap.is_finite() and outcome == int(gap > 0), 'Finite consistent signed gap')
        pairs[key][method] = target, outcome
        rows_by_method[method] += 1
        state = ('positive_5' if gap == 5 else 'negative_5' if gap == -5 else
                 'ties' if gap == 0 else 'other')
        boundaries[method][state] += 1

    require(row_count == 3920 and len(pairs) == 1960, 'Rows and pairs')
    success, paired_table, cells, seeds = Counter(), Counter(), Counter(), Counter()
    structure_differences = defaultdict(list)
    structure_cells, seed_cells = defaultdict(set), defaultdict(set)
    for (cell, seed), methods in pairs.items():
        require(set(methods) == {'locked2C', 'rndC'}, 'Complete method pair')
        (left_target, left), (right_target, right) = methods['locked2C'], methods['rndC']
        require(left_target == right_target, 'Paired target equality')
        paired_table[(left, right)] += 1
        success['locked2C'] += left
        success['rndC'] += right
        structure_differences[left_target].append(left - right)
        cells[cell] += 1
        seeds[seed] += 1
        structure_cells[left_target].add(cell)
        seed_cells[seed].add(cell)
    require(len(structure_differences) == 1884 and len(cells) == 49, 'Structures and cells')
    require(set(cells.values()) == {40}, 'Forty paired draws per cell')
    require(set(seeds) == {str(i) for i in range(100, 140)} and set(seeds.values()) == {49},
            'Fixed complete seed grid')
    counts = {'rows': row_count, 'pairs': len(pairs), 'structures': len(structure_differences),
              'parameter_cells': len(cells)}
    table = {'both_success': paired_table[(1, 1)], 'locked_only': paired_table[(1, 0)],
             'random_only': paired_table[(0, 1)], 'neither': paired_table[(0, 0)],
             'unresolved_pairs': 0}
    draw_effect = 100 * Fraction(success['locked2C'] - success['rndC'], len(pairs))
    equal_effect = 100 * sum((Fraction(sum(v), len(v)) for v in structure_differences.values()),
                             Fraction()) / len(structure_differences)
    reuse = {'distinct_seeds': len(seeds),
             'extra_target_draws': len(pairs) - len(structure_differences),
             'seeds_in_multiple_parameter_cells': sum(len(v) > 1 for v in seed_cells.values()),
             'structures_in_multiple_parameter_cells': sum(len(v) > 1 for v in structure_cells.values())}
    result_path = evidence / 'result.json'
    result = json.loads(result_path.read_text())
    analysis = result['analysis']
    require(result['verified'] is True and result['kind'] == 'real', 'Verified real result')
    require(analysis['counts'] == counts and analysis['paired_table'] == table, 'Recorded counts/table')
    require(analysis['reuse'] == reuse, 'Recorded dependence metadata')
    require(abs(analysis['difference_pp_locked_minus_random'] - float(draw_effect)) < 1e-10,
            'Recorded paired draw effect')
    require(abs(analysis['equal_weight_structure_difference_pp'] - float(equal_effect)) < 1e-10,
            'Recorded equal-structure effect')
    for method in success:
        recorded = analysis['methods'][method]
        require(recorded['successes'] == success[method] and recorded['missing'] == 0,
                'Recorded successes and missingness')
        require(recorded['intended_denominator'] == 1960 and recorded['observed_denominator'] == 1960,
                'Recorded denominators')
        require(abs(recorded['success_percent'] - 100 * success[method] / 1960) < 1e-10,
                'Recorded method percentage')
        require(recorded['row_states']['window_boundary'] == boundaries[method]['positive_5']
                + boundaries[method]['negative_5'], 'Recorded boundary count')
        require(recorded['row_states']['tie'] == boundaries[method]['ties'], 'Recorded tie count')

    protocol_hash = sha256(protocol)
    require(protocol_hash == sha256(runtime / 'snapshot/pcr005-protocol.md'), 'Frozen protocol identity')
    status = json.loads((evidence / 'status-after-pilot.json').read_text())
    job = next(j for j in status['jobs'] if j['stream'] == 'PCR-005')
    result_hash = sha256(result_path)
    require(result_hash == job['output_hash'] == sha256(runtime / 'results' / (job['key'] + '.json')),
            'Result/ledger/runtime identity')
    require(job['protocol'] == 'phase2-r1:' + protocol_hash, 'Ledger protocol identity')
    config_path = runtime / 'config.json'
    config = json.loads(config_path.read_text())
    snapshot = runtime / 'snapshot'
    snapshot_hashes = {str(p.relative_to(snapshot)): sha256(p) for p in snapshot.rglob('*')
                       if p.is_file() and '__pycache__' not in p.parts}
    require(snapshot_hashes == config['snapshot_sha256'], 'Complete frozen source manifest')
    require(sha256(Path(config['python'])) == config['python_sha256'], 'Runtime interpreter identity')
    lock = Path.home() / 'Research/phase1-validation-20261129/requirements.lock'
    require(sha256(lock) == config['requirements_sha256'], 'Environment lock identity')
    health = json.loads((evidence / 'health.json').read_text())
    batch = json.loads((evidence / 'batch.json').read_text())
    require(batch['configuration_sha256'] == sha256(config_path), 'Batch configuration identity')
    require(batch['attempt'] == 1 and job['attempts'] == 1 and job['state'] == 'verified', 'First verified attempt')
    require(all(health[stage]['healthy'] for stage in ('pre', 'post')), 'Recorded pre/post health')
    require(all(j['state'] == 'blocked' and j['attempts'] == 0 for j in status['jobs']
                if j['stream'] != 'PCR-005'), 'Other scientific gates retained')
    script = Path(__file__).resolve()
    report = {
        'status': 'pass', 'observed_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'Independent scalar aggregates and artifact identity; no bootstrap rerun or author folding reproduction',
        'method': 'Separate standard-library CSV/Decimal parser and exact Fraction arithmetic; no project imports',
        'command': shlex.join([sys.executable, '-B', str(script), '--runtime', str(runtime),
                               '--evidence', str(evidence), '--protocol', str(protocol)]),
        'report_capture': 'Redirect stdout to independent-audit.json; the script writes no files',
        'environment': {'python': sys.executable, 'python_version': platform.python_version(),
                        'python_sha256': sha256(Path(sys.executable)), 'platform': platform.platform()},
        'source_hashes': {'audit_script_sha256': sha256(script), 'archive_sha256': archive_hash,
                          'result_sha256': result_hash, 'protocol_sha256': protocol_hash,
                          'runtime_config_sha256': sha256(config_path),
                          'runtime_python_sha256': config['python_sha256'],
                          'requirements_lock_sha256': config['requirements_sha256'],
                          'status_receipt_sha256': sha256(evidence / 'status-after-pilot.json'),
                          'batch_receipt_sha256': sha256(evidence / 'batch.json'),
                          'health_receipt_sha256': sha256(evidence / 'health.json')},
        'runtime_source_revision': config['source_revision'],
        'snapshot_manifest_match': True, 'snapshot_file_count': len(snapshot_hashes),
        'archive_bytes': len(raw), 'counts': counts, 'rows_by_method': rows_by_method,
        'paired_table': table, 'successes': success,
        'success_rates_percent': {m: 100 * success[m] / 1960 for m in success},
        'draw_effect_exact_pp': str(draw_effect), 'draw_effect_pp': float(draw_effect),
        'equal_structure_effect_exact_pp': str(equal_effect), 'equal_structure_effect_pp': float(equal_effect),
        'signed_boundary_counts': boundaries,
        'structure_multiplicity_histogram': dict(sorted(Counter(map(len, structure_differences.values())).items())),
        'seed_grid': '100..139, all 49 cells; 40 pairs per cell', 'reuse': reuse,
        'operational_acceptance': {'attempt': 1, 'pre_health_passed': True, 'post_health_passed': True,
                                   'other_streams_blocked_zero_attempts': True,
                                   'elapsed_seconds': batch['elapsed_seconds'],
                                   'peak_sampled_rss_bytes': batch['peak_sampled_rss_bytes'],
                                   'minimum_sampled_free_bytes': batch['minimum_sampled_free_bytes']},
        'limitations': ['No independent bootstrap rerun', 'Same published synthetic archive, not held-out biological evidence',
                       'No recovery or rerun of author folding software',
                       'Health receipts establish observed probes, not physical household-device behaviour'],
    }
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
