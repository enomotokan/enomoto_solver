# サブ MIP の畳みの数えの集計。使い方: python3 summ.py res.jsonl <ログの置き場>
import gzip, json, os, re, statistics as S, sys
H = re.compile(r'MIP_FOLD_COUNT (submip_pre|submip): free n (\d+) m (\d+) \(of n (\d+)\) -> (?:n (\d+) m (\d+) .*?|no fold )in ([\d.]+)s; id (\d+), groups ok (\d+) vr (\d+) pm1 (\d+) tu (\d+)')
Q = re.compile(r'MIP_FOLD_COUNT span: id (\d+) depth (\d+) secs (\S+) work (\S+)')
T = re.compile(r'TICKS cpu [\d.]+ total (\d+)')
R = [json.loads(l) for l in open(sys.argv[1])]
tot = {k: [0, 0, 0, 0] for k in ('submip', 'submip_pre')}; g = {k: [0] * 4 for k in tot}; sh = {k: [] for k in tot}
rows = []; allspan = allcnt = 0
for r in R:
    x = r['result']; f = f"{sys.argv[2]}/{r['tag']}_{r['problem']}_s{r['seed']}_t1.log.gz"
    h = {'submip': {}, 'submip_pre': {}}; sp = {}; cs = {'submip': 0.0, 'submip_pre': 0.0}; top = 0.0; tw = 0.0
    for l in gzip.open(f, 'rt', errors='replace'):
        if m := H.search(l):
            k, n, i = m[1], int(m[2]), int(m[8]); nr = int(m[5]) if m[5] else n; mr = int(m[6]) if m[6] else int(m[3])
            h[k].setdefault(i, (n, nr, int(m[3]), mr, float(m[7]))); cs[k] += float(m[7])
            for t in range(4): g[k][t] += int(m[9 + t])
        elif m := Q.search(l):
            sp[int(m[1])] = (int(m[2]), float(m[3]), float(m[4]))
            if m[2] == '0': top += float(m[3]); tw += float(m[4])
    w = x.get('time') or r['wall']; o = {}
    for k in h:
        V = {i: v for i, v in h[k].items() if v[0] > 0}; c = [i for i, v in V.items() if v[1] <= 0.95 * v[0]]
        tot[k][0] += len(V); tot[k][1] += sum(v[1] < v[0] or v[3] < v[2] for v in V.values()); tot[k][2] += len(c); tot[k][3] += bool(c)
        q = [V[i][1] / V[i][0] for i in c]; sh[k] += q
        # 列が減る回のサブ MIP の秒 (入れ子は、祖先が数えに入っていれば重ねない代わりに深さ 0 だけ) と、秒 × 列の縮み (= 比例で軽くなるとした得の上限)
        s0 = sum(sp[i][1] for i in c if i in sp and sp[i][0] == 0); s1 = sum(sp[i][1] * (1 - V[i][1] / V[i][0]) for i in c if i in sp and sp[i][0] == 0)
        o[k] = (len(V), len(c), S.median(q) if q else None, s0 / w, s1 / w)
    allspan += top; allcnt += cs['submip_pre']
    rows.append((r['problem'], x.get('status'), w, len(sp), top / w, cs['submip'] / max(top, 1e-9), cs['submip_pre'] / max(top, 1e-9), o))
print('| 問題 | 秒 | サブMIP の回 | サブMIP の秒の割合 | 詰めた後: 列が5%以上減る回/数えた回 (縮みの中央) | 前処理の後: 同じ | その回の秒の割合 (前処理の後) | 得の上限 | 数えの秒 ÷ サブMIP (前処理の後) |')
print('|' + '---|' * 9)
fm = lambda o: f"{o[1]}/{o[0]}" + (f" ({o[2]:.2f})" if o[2] is not None else '')
for p, st, w, n, sf, c1, c2, o in sorted(rows, key=lambda t: (-t[7]['submip_pre'][4], -t[7]['submip'][4])):
    a, b = o['submip'], o['submip_pre']
    if a[1] or b[1]: print(f"| {p} | {w:.0f} | {n} | {100*sf:.1f}% | {fm(a)} | {fm(b)} | {100*b[3]:.1f}% | {100*b[4]:.1f}% | {c2:.3f} |")
print()
for k in tot: print(k, '数えた回', tot[k][0], '畳めた回', tot[k][1], '列 5% 以上', tot[k][2], '問題', tot[k][3], '縮みの中央', round(S.median(sh[k]), 3) if sh[k] else None, '組 ok/vr/pm1/tu', g[k])
A = [t for t in rows if t[4] >= .05]
print('問題', len(rows), 'サブ MIP の時間が 5% 以上', len(A), '割合の中央', round(S.median(t[4] for t in rows), 3), '数えの秒/サブ MIP の秒 (前処理の後)', round(allcnt / allspan, 4))
for k in tot: print(k, '列が減り、かつサブ MIP の時間 5% 以上:', [t[0] for t in A if t[7][k][1]]); print('  うち列が減る回の秒が全体の 5% 以上:', [t[0] for t in A if t[7][k][3] >= .05])
