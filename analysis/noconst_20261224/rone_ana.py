# python3 rone_ana.py: P58 ×1・1T の値ごとの腕 (res_r_one.jsonl) を既定 n0・まとめ nR (res_r_p58.jsonl) と比べる。道筋 = ノード数か手間
import collections, gzip, json, math, random, re
T = {}
for f in ('res_r_p58.jsonl', 'res_r_one.jsonl'):
    for l in open(f):
        r = json.loads(l); x = r['result']
        if '__' in r['problem'] or r['seed'] != 1: continue
        m = re.findall(r'^MIP: TICKS cpu \S+ total (\d+)', gzip.open(f"../removeC_20261224/logs/{r['tag']}_{r['problem']}_s{r['seed']}.log.gz", 'rt').read(), re.M)
        T[r['problem'], r['tag']] = (int(m[-1]) * 1e-9 if m else 0.0, x['status'], x.get('objective'), x.get('nodes'), x.get('time'))
P = sorted({p for p, t in T if t == 'n0'}); print(len(P), '問 既定で解けた', sum(T[p, 'n0'][1] == 'optimal' for p in P))
for t in ('r_eqr', 'r_gap1r', 'r_dens', 'r_lit', 'r_age', 'r_tab', 'r_gap1', 'nR'):
    lr = {p: math.log((T[p, t][0] + 10) / (T[p, 'n0'][0] + 10)) for p in P}
    # 解けた問題だけで道筋を見る (時間切れの問題は切れる所が揺れる)。時間切れの問題は別に数える
    S = [p for p in P if T[p, t][1] == T[p, 'n0'][1] == 'optimal' or T[p, t][1] != T[p, 'n0'][1]]
    nd = [p for p in S if T[p, t][3] != T[p, 'n0'][3]]
    tk = [p for p in S if p not in nd and abs(T[p, t][0] - T[p, 'n0'][0]) > 1e-3 * max(T[p, 'n0'][0], 1e-3)]
    v = list(lr.values()); rng = random.Random(1); b = sorted(sum(rng.choices(v, k=len(v))) / len(v) for _ in range(4000))
    bad = [p for p in P if T[p, t][1] == T[p, 'n0'][1] == 'optimal' and abs(T[p, t][2] - T[p, 'n0'][2]) > 1e-6 * max(1, abs(T[p, 'n0'][2]))]
    print(f"{t:8s} 比 {math.exp(sum(v)/len(v)):.3f} [{math.exp(b[100]):.3f}, {math.exp(b[3899]):.3f}] 解けた {sum(T[p, t][1] == 'optimal' for p in P)} ノード違い {len(nd)} 手間だけ違い {len(tk)} 値の違い {bad}")
    q = sorted(((math.exp(x), p) for p, x in lr.items() if abs(x) > .05), reverse=True)
    print('    ', ' '.join(f'{p}:{r:.2f}' for r, p in q)); print('     時間切れ同士でノード違い', sum(1 for p in P if p not in S and T[p,t][3] != T[p,'n0'][3]), '| 違う問題', ' '.join(nd + tk))
