# -*- coding: utf-8 -*-
"""Read-only GGUF header parser: per-tensor name/dims/type, aggregated GEMM FLOPs by weight type.

No gguf package needed. Usage:
  python -X utf8 gguf_shapes.py --gguf <path> [--json out.json]
"""
import argparse
import json
import struct

SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}


class R:
    def __init__(self, f):
        self.f = f

    def u32(self):
        return struct.unpack('<I', self.f.read(4))[0]

    def u64(self):
        return struct.unpack('<Q', self.f.read(8))[0]

    def s(self):
        n = self.u64()
        return self.f.read(n).decode('utf-8', 'replace')

    def skip_value(self, vt):
        if vt == 8:
            self.s(); return
        if vt == 9:
            et = self.u32(); n = self.u64()
            for _ in range(n):
                self.skip_value(et)
            return
        self.f.read(SIZES[vt])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--gguf', required=True)
    ap.add_argument('--json', default='')
    a = ap.parse_args()

    with open(a.gguf, 'rb') as f:
        magic = f.read(4)
        if magic != b'GGUF':
            raise SystemExit('not a gguf: %r' % magic)
        r = R(f)
        ver = r.u32(); n_tensors = r.u64(); n_kv = r.u64()
        for _ in range(n_kv):
            r.s(); vt = r.u32(); r.skip_value(vt)
        tensors = []
        for _ in range(n_tensors):
            name = r.s(); nd = r.u32()
            dims = [r.u64() for _ in range(nd)]
            ttype = r.u32(); off = r.u64()
            tensors.append({'name': name, 'dims': dims, 'type': ttype, 'offset': off})

    # GGUF dim0 is the innermost (k) for linear weights: rows = prod(dims[1:]) (or 1 if 1-D)
    agg = {}
    rows = []
    for t in tensors:
        d = t['dims']
        if len(d) < 2:
            rows.append((t['name'], t['type'], d, 0, 0))
            continue
        k = d[0]
        n = 1
        for x in d[1:]:
            n *= x
        flops = 2 * n * k          # one token
        agg.setdefault(t['type'], {'tensors': 0, 'params': 0, 'flops_per_token': 0})
        agg[t['type']]['tensors'] += 1
        agg[t['type']]['params'] += n * k
        agg[t['type']]['flops_per_token'] += flops
        rows.append((t['name'], t['type'], d, n, k))

    print('[gguf] version=%d tensors=%d kv=%d' % (ver, n_tensors, n_kv))
    print('[gguf] by_type (type: tensors, params, GFLOP/token):')
    for ty in sorted(agg):
        v = agg[ty]
        print('  %2d : %5d  %12d  %8.3f' % (ty, v['tensors'], v['params'], v['flops_per_token'] / 1e9))

    if a.json:
        with open(a.json, 'w', encoding='utf-8') as o:
            json.dump({'agg': agg, 'tensors': rows}, o, ensure_ascii=False, indent=1)
        print('[gguf] wrote', a.json)


if __name__ == '__main__':
    main()
