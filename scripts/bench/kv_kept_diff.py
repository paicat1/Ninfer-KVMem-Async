# -*- coding: utf-8 -*-
"""kv_kept_diff.py -- compare KVMem scoring selections between two engine logs.

Pairing rule (same as the r1c V5 extraction): every `kvmem_score: CONSUME` line is
paired with the closest preceding `kvmem_score: KEPT` line. The KEPT line carries the
full selected-block set; the CONSUME line carries n_blocks and sum_score.

Segments: `req#N started` opens a segment, `req#N done` closes it. With --req N only
pairs whose line index falls inside that segment are compared (logs that hold several
requests in one file stay separable). If the opening line is absent the segment starts
at the file head; if the closing line is absent it runs to EOF.

Compare order: pair count -> per-ordinal n_blocks -> kept set -> sum_score.
sum_score is compared with an absolute tolerance (default 1e-3) because the printed
value is %.3f and reduction order may float.

Exit codes: 0 = identical, 1 = divergence, 2 = usage/segment error.

Usage:
    python scripts/bench/kv_kept_diff.py --a logs/test_r1b.log --b logs/test_r1c.log --req 1
    python scripts/bench/kv_kept_diff.py --a A.log --b B.log --req 1 --json
    python scripts/bench/kv_kept_diff.py --selftest
"""

import argparse
import json
import os
import re
import sys
import tempfile

KEPT_PREFIX = 'kvmem_score: KEPT'
CONSUME_PREFIX = 'kvmem_score: CONSUME'

RE_START = re.compile(r'\breq#(\d+) started\b')
RE_DONE = re.compile(r'\breq#(\d+) done\b')
RE_NBLOCKS = re.compile(r'\bn_blocks=(\d+)')
RE_SUM = re.compile(r'\bsum_score=([-+0-9.eE]+)')


class Pair(object):
    __slots__ = ('ordinal', 'kept', 'n_blocks', 'sum_score', 'kept_line', 'consume_line')

    def __init__(self, ordinal, kept, n_blocks, sum_score, kept_line, consume_line):
        self.ordinal = ordinal
        self.kept = kept
        self.n_blocks = n_blocks
        self.sum_score = sum_score
        self.kept_line = kept_line
        self.consume_line = consume_line


def read_lines(path):
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        return f.read().splitlines()


def segment_bounds(lines, req):
    """Return (start, end) line indices [start, end) for req#<req>; None when absent."""
    if req is None:
        return 0, len(lines)
    start = None
    for i, ln in enumerate(lines):
        m = RE_START.search(ln)
        if m and int(m.group(1)) == req:
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start, len(lines)):
        m = RE_DONE.search(lines[j])
        if m and int(m.group(1)) == req:
            end = j + 1
            break
    return start, end


def extract_pairs(lines, start, end):
    pairs = []
    last_kept = None
    last_kept_line = None
    for ln in lines[start:end]:
        if ln.startswith(KEPT_PREFIX):
            last_kept = [int(x) for x in ln[len(KEPT_PREFIX):].split()]
            last_kept_line = ln
        elif ln.startswith(CONSUME_PREFIX):
            m_nb = RE_NBLOCKS.search(ln)
            m_sum = RE_SUM.search(ln)
            pairs.append(Pair(
                len(pairs) + 1,
                last_kept if last_kept is not None else [],
                int(m_nb.group(1)) if m_nb else None,
                float(m_sum.group(1)) if m_sum else None,
                last_kept_line if last_kept_line is not None else '',
                ln,
            ))
    return pairs


def compare(a_pairs, b_pairs, tol):
    """Return (ok, report dict). Compares count, then ordinal by ordinal."""
    report = {
        'pairs_a': len(a_pairs),
        'pairs_b': len(b_pairs),
        'count_equal': len(a_pairs) == len(b_pairs),
        'first_divergence': None,
        'n_blocks_mismatches': 0,
        'kept_mismatches': 0,
        'sum_mismatches': 0,
        'max_sum_abs_diff': 0.0,
    }
    first = None
    for i in range(min(len(a_pairs), len(b_pairs))):
        pa, pb = a_pairs[i], b_pairs[i]
        field = None
        if pa.n_blocks != pb.n_blocks:
            field = 'n_blocks'
            report['n_blocks_mismatches'] += 1
        elif pa.kept != pb.kept:
            field = 'kept'
            report['kept_mismatches'] += 1
        elif pa.sum_score is not None and pb.sum_score is not None:
            d = abs(pa.sum_score - pb.sum_score)
            report['max_sum_abs_diff'] = max(report['max_sum_abs_diff'], d)
            if d > tol:
                field = 'sum_score'
                report['sum_mismatches'] += 1
        if field and first is None:
            first = {
                'ordinal': pa.ordinal,
                'field': field,
                'a_line': pa.consume_line,
                'b_line': pb.consume_line,
                'a_kept': pa.kept_line,
                'b_kept': pb.kept_line,
            }
    if first is None and len(a_pairs) != len(b_pairs):
        first = {
            'ordinal': min(len(a_pairs), len(b_pairs)) + 1,
            'field': 'count',
            'a_line': '<end of A>',
            'b_line': '<end of B>',
            'a_kept': '',
            'b_kept': '',
        }
    report['first_divergence'] = first
    ok = (first is None)
    return ok, report


def print_report(path_a, path_b, req, ok, report):
    print('A = %s' % path_a)
    print('B = %s' % path_b)
    print('req = %s' % ('all' if req is None else req))
    print('pairs A = %d, pairs B = %d, count_equal = %s'
          % (report['pairs_a'], report['pairs_b'], report['count_equal']))
    print('n_blocks mismatches = %d, kept mismatches = %d, sum_score mismatches = %d, max |dsum| = %.6f'
          % (report['n_blocks_mismatches'], report['kept_mismatches'],
             report['sum_mismatches'], report['max_sum_abs_diff']))
    fd = report['first_divergence']
    if fd is None:
        print('VERDICT: IDENTICAL')
        return
    print('VERDICT: DIVERGENT at ordinal=%d field=%s' % (fd['ordinal'], fd['field']))
    print('A line: %s' % fd['a_line'])
    print('B line: %s' % fd['b_line'])
    if fd['field'] in ('kept', 'count'):
        print('A kept: %s' % fd['a_kept'])
        print('B kept: %s' % fd['b_kept'])


def run_compare(path_a, path_b, req, tol, as_json):
    lines_a = read_lines(path_a)
    lines_b = read_lines(path_b)
    ba = segment_bounds(lines_a, req)
    bb = segment_bounds(lines_b, req)
    if ba is None or bb is None:
        side = 'A' if ba is None else 'B'
        print('ERROR: req#%s segment not found in %s' % (req, side))
        return 2
    a_pairs = extract_pairs(lines_a, ba[0], ba[1])
    b_pairs = extract_pairs(lines_b, bb[0], bb[1])
    ok, report = compare(a_pairs, b_pairs, tol)
    if as_json:
        print(json.dumps({'a': path_a, 'b': path_b, 'req': req, 'ok': ok, 'report': report},
                         ensure_ascii=False, indent=1))
    else:
        print_report(path_a, path_b, req, ok, report)
    return 0 if ok else 1


def _write(path, lines):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')


def selftest():
    tmp = tempfile.mkdtemp(prefix='kv_kept_diff_selftest_')
    head = ['2026-01-01 00:00:00.000  INFO  req#1 started | openai-chat non-stream']
    tail = ['2026-01-01 00:00:09.000  INFO  req#1 done | openai-chat | stop token']

    def block(ids, n_blocks, sum_score):
        return [
            'kvmem_score: KEPT ' + ' '.join(str(x) for x in ids),
            ('kvmem_score: CONSUME label=text_prefill n_blocks=%d budget_blocks=9 '
             'sink_blocks=1 recent_blocks=0 kept=%d skip=0 kept_range=[%d,%d] sum_score=%.3f '
             'query_tokens=10 oracle_ok=1 issued=1 consumed=1'
             % (n_blocks, len(ids), ids[0], ids[-1], sum_score)),
        ]

    base = head + block([0, 1, 2, 3], 4, 10.0) + block([4, 5, 6], 7, 10.0) + tail
    same = list(base)
    # divergence: same shape, third kept id of the second pair changed 6 -> 9
    diff = head + block([0, 1, 2, 3], 4, 10.0) + block([4, 5, 9], 7, 10.0) + tail
    # sum-only drift inside tolerance (printed %.3f, so 10.001 is a real 0.001 delta)
    drift = head + block([0, 1, 2, 3], 4, 10.0) + block([4, 5, 6], 7, 10.001) + tail
    # sum drift beyond tolerance
    over = head + block([0, 1, 2, 3], 4, 10.0) + block([4, 5, 6], 7, 10.002) + tail

    pa = os.path.join(tmp, 'a.log')
    ps = os.path.join(tmp, 'same.log')
    pd = os.path.join(tmp, 'diff.log')
    pdr = os.path.join(tmp, 'drift.log')
    pov = os.path.join(tmp, 'over.log')
    _write(pa, base)
    _write(ps, same)
    _write(pd, diff)
    _write(pdr, drift)
    _write(pov, over)

    failures = []

    ok, rep = compare(extract_pairs(base, 0, len(base)), extract_pairs(same, 0, len(same)), 1e-3)
    print('[selftest] identical case: ok=%s pairs=%d' % (ok, rep['pairs_a']))
    if not ok:
        failures.append('identical case reported divergence at %r' % (rep['first_divergence'],))

    a = extract_pairs(read_lines(pa), 0, len(read_lines(pa)))
    b = extract_pairs(read_lines(pd), 0, len(read_lines(pd)))
    ok2, rep2 = compare(a, b, 1e-3)
    fd = rep2['first_divergence'] or {}
    print('[selftest] divergent case: ok=%s ordinal=%s field=%s'
          % (ok2, fd.get('ordinal'), fd.get('field')))
    if ok2 or fd.get('ordinal') != 2 or fd.get('field') != 'kept':
        failures.append('divergent case expected ordinal=2 field=kept, got %r' % (fd,))

    ok3, rep3 = compare(a, extract_pairs(read_lines(pdr), 0, len(read_lines(pdr))), 1e-3)
    print('[selftest] sum-drift case (0.001 <= tol): ok=%s max|dsum|=%.6f'
          % (ok3, rep3['max_sum_abs_diff']))
    if not ok3:
        failures.append('sum drift inside tolerance was flagged as divergence')

    ok4, rep4 = compare(a, extract_pairs(read_lines(pov), 0, len(read_lines(pov))), 1e-3)
    fd4 = rep4['first_divergence'] or {}
    print('[selftest] sum-over case (0.002 > tol): ok=%s ordinal=%s field=%s max|dsum|=%.6f'
          % (ok4, fd4.get('ordinal'), fd4.get('field'), rep4['max_sum_abs_diff']))
    if ok4 or fd4.get('field') != 'sum_score':
        failures.append('sum drift beyond tolerance was not flagged as sum_score divergence')

    if failures:
        print('SELFTEST: FAIL')
        for f in failures:
            print('  - ' + f)
        return 1
    print('SELFTEST: PASS (4 cases, tmp=%s)' % tmp)
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description='Compare KVMem KEPT/CONSUME selections between two logs.')
    ap.add_argument('--a', help='log A (baseline)')
    ap.add_argument('--b', help='log B (candidate)')
    ap.add_argument('--req', type=int, default=1, help='req#N segment to compare (default 1; 0 = whole file)')
    ap.add_argument('--tol', type=float, default=1e-3, help='sum_score absolute tolerance (default 1e-3)')
    ap.add_argument('--json', action='store_true', help='machine-readable output')
    ap.add_argument('--selftest', action='store_true', help='run built-in sample tests')
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()
    if not args.a or not args.b:
        ap.error('--a and --b are required unless --selftest')
    req = None if args.req == 0 else args.req
    return run_compare(args.a, args.b, req, args.tol, args.json)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
