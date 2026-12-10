"""LRNVB 段 1 の集計: python3 vbsumm.py res3_4t.jsonl。周の中の最大を問題ごとにとって足す (印 G/B/N × [本数, 新しい, 張り付き])"""
import json, sys
solu = {}
for l in open('../../scripts/miplib2017-v31.solu'):
    t = l.split()
    if len(t) >= 3 and t[0] == '=opt=': solu[t[1]] = float(t[2])
for f in sys.argv[1:]:
    tot = {'vbc': [[0]*3 for _ in range(3)], 'vbi': [[0]*3 for _ in range(3)]}; impl = 0; rows = []; bad = []
    for l in open(f):
        r = json.loads(l); s = r['result']; p = r['problem']
        if p in solu and s['status'] == 'optimal' and abs(s['objective'] - solu[p]) > 1e-6 * max(1, abs(solu[p])): bad.append(p)
        ds = [json.loads(k.split(': ', 1)[1]) for k in r['keep'] if k.startswith('LRNDIAG')]
        if not ds: continue
        mi = max(d['vbimpl'] for d in ds); impl += mi
        line = {}
        for key in ('vbc', 'vbi'):
            for c in range(3):
                for q in range(3):
                    m = max(d[key][c][q] for d in ds); tot[key][c][q] += m
                    line[(key, c, q)] = m
        n = sum(line[(k, c, 0)] for k in ('vbc', 'vbi') for c in range(3))
        if n: rows.append((p, [[line[('vbc', c, q)] for q in range(3)] for c in range(3)], [[line[('vbi', c, q)] for q in range(3)] for c in range(3)], mi))
    print(f"== {f}: 誤答 {bad}  VB_IMPL の本数の和 {impl}")
    print(f"  連続列   G {tot['vbc'][0]}  B {tot['vbc'][1]}  印なし {tot['vbc'][2]}   ([本数, implied_bounds に無い, 根の LP で張り付き])")
    print(f"  一般整数 G {tot['vbi'][0]}  B {tot['vbi'][1]}  印なし {tot['vbi'][2]}")
    for p, c, i, mi in sorted(rows, key=lambda x: -sum(v[0] for v in x[1] + x[2])):
        print(f"   {p}: 連続 {c} 一般整数 {i} VB_IMPL {mi}")
