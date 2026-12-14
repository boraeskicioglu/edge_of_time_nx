"""Archive validation logs and compare GPU work by shader AND test mode.

Rows contain cumulative averages: only each uninterrupted run's last row counts.
VERIFY timings never enter performance comparisons. Supports 0.1.0 and 0.1.1.
"""
from pathlib import Path
import argparse
import datetime
import hashlib
import json
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
MEASUREMENT = re.compile(
    r'backend=(\w+) shader=(\w+)(?: mode=(\w+))? draws=(\d+) '
    r'gpu_ms=([\d.]+) (presented|submitted)_fps=([\d.]+)')
STOCK = (1020000000, 307200000, 1331200000)


def parse(path):
    text = path.read_text(encoding='utf-8', errors='replace')
    rows, runs = [], []
    for match in MEASUREMENT.finditer(text):
        row = dict(backend=match[1], shader=match[2], mode=match[3] or 'query',
                   draws=int(match[4]), gpu_ms=float(match[5]),
                   submission_fps=float(match[7]))
        if row['draws'] <= 0:
            raise ValueError('non-positive cumulative draw count')
        key = tuple(row[k] for k in ('backend', 'shader', 'mode'))
        previous = runs[-1][-1] if runs else None
        if (previous is None or key != tuple(previous[k] for k in ('backend', 'shader', 'mode'))
                or previous['draws'] >= row['draws']):
            runs.append([])
        runs[-1].append(row)
        rows.append(row)
    totals, endpoints = {}, []
    for run in runs:
        row = run[-1]
        endpoints.append(dict(row, cumulative_rows=len(run)))
        modes = totals.setdefault(row['shader'], {})
        value = modes.setdefault(row['mode'], dict(draws=0, gpu_ms_sum=0., run_count=0))
        value['draws'] += row['draws']
        value['gpu_ms_sum'] += row['draws'] * row['gpu_ms']
        value['run_count'] += 1
    for modes in totals.values():
        for value in modes.values():
            value['gpu_ms'] = value.pop('gpu_ms_sum') / value['draws']
    clocks = sorted(set(tuple(map(int, m)) for m in re.findall(
        r'clocks_hz cpu=(\d+) gpu=(\d+) mem=(\d+)', text)))
    clock_statuses = re.findall(r'clocks_hz [^\n]* rc=([^\s]+)', text)
    clock_reads_ok = bool(clock_statuses) and all(
        status == '00000000,00000000,00000000' for status in clock_statuses)
    verifications = [dict(shader=m[0], mismatch=int(m[1]), readback=int(m[2]))
                     for m in re.findall(r'txq_verify shader=(\w+) mismatch=(\d+) readback=(\d+)', text)]
    fatal_markers = [line for line in text.splitlines() if re.search(
        r'unfreed memory blocks|TXQ VERIFY FAILED|result=FAIL|\bfatal\b|\bdevice lost\b', line, re.I)]
    return dict(measurements=rows, runs=endpoints, by_shader_mode=totals,
        by_shader={name: modes['query'] for name, modes in totals.items() if 'query' in modes},
        clocks_hz=clocks, clock_reads_ok=clock_reads_ok,
        all_observed_clocks_stock=clock_reads_ok and clocks == [STOCK],
        compiler_matches=re.findall(r'compiler (\w+) host_console_identical=1', text),
        compiler_summary=[dict(compared=int(n), mismatches=int(b)) for n, b in
                          re.findall(r'compiler compared=(\d+) mismatches=(\d+)', text)],
        txq_verifications=verifications, normal_exit_marker='normal exit' in text,
        result_pass_marker='result=PASS' in text, device_destroy_error='unfreed memory blocks' in text,
        fatal_markers=fatal_markers, presentation=re.findall(r'requested_immediate=[^\r\n]+', text))


def compare(results):
    original, candidates = {}, {}
    nvk = results['nvk']['by_shader_mode']
    for shader, modes in results['deko3d']['by_shader_mode'].items():
        query, table = modes.get('query'), modes.get('table')
        n = nvk.get(shader, {}).get('query')
        if query and n:
            original[shader] = dict(deko_gpu_ms=query['gpu_ms'], nvk_gpu_ms=n['gpu_ms'],
                deko_extra_gpu_percent=100 * (query['gpu_ms'] / n['gpu_ms'] - 1))
        if query and table:
            candidates[shader] = dict(query_gpu_ms=query['gpu_ms'], table_gpu_ms=table['gpu_ms'],
                query_draws=query['draws'], table_draws=table['draws'],
                gpu_time_reduction_percent=100 * (1 - table['gpu_ms'] / query['gpu_ms']),
                isolated_draw_throughput_increase_percent=100 * (query['gpu_ms'] / table['gpu_ms'] - 1),
                table_extra_gpu_percent_vs_nvk=(100 * (table['gpu_ms'] / n['gpu_ms'] - 1)) if n else None)
    return original, candidates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--folder', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True, help='New batch directory; originals cannot change')
    ap.add_argument('--date-received', default=datetime.date.today().isoformat())
    args = ap.parse_args()
    originals = args.output / 'originals'
    originals.mkdir(parents=True, exist_ok=True)
    inputs, missing = {}, []
    for backend in ('deko3d', 'nvk'):
        for suffix in ('', '-stderr'):
            name = f'eot-gpu-{backend}{suffix}.log'
            source, target = args.folder / name, originals / name
            if not source.exists():
                if not suffix:
                    raise FileNotFoundError(source)
                missing.append(name)
                continue
            if target.exists() and target.read_bytes() != source.read_bytes():
                raise ValueError('original archive would change ' + name)
            if not target.exists():
                shutil.copyfile(source, target)
            inputs[name] = dict(sha256=hashlib.sha256(target.read_bytes()).hexdigest(), bytes=target.stat().st_size)
    results = {name: parse(originals / f'eot-gpu-{name}.log') for name in ('deko3d', 'nvk')}
    original, candidates = compare(results)
    for backend, result in results.items():
        name = f'eot-gpu-{backend}-stderr.log'
        result['stderr_supplied'] = name in inputs
        result['stderr_empty'] = inputs[name]['bytes'] == 0 if name in inputs else None
        result['stderr_fatal_markers'] = parse(originals / name)['fatal_markers'] if name in inputs else None
    report = dict(schema_version=2, date_received=args.date_received, inputs=inputs, missing_inputs=missing,
        backends=results, gpu_comparison=original, txq_comparison=candidates,
        claims=dict(game_fps_measured=False, image_parity_proven=False, deko_twice_as_fast=False,
            note='Cumulative rows counted once per shader/mode/run. VERIFY excluded from performance comparisons. '
                 'Submitted/present-call rate is not displayed frame rate. Clock claims use observed successful reads only. '
                 'A zero verification flag covers the executed dummy-input paths; no forced-mismatch positive control was run.'))
    (args.output / 'analysis.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(gpu_comparison=original, txq_comparison=candidates,
        deko_compiler_matches=results['deko3d']['compiler_matches'],
        deko_result_pass=results['deko3d']['result_pass_marker'],
        deko_teardown_error=results['deko3d']['device_destroy_error']), indent=2))


if __name__ == '__main__':
    main()
