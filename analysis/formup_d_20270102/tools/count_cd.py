"""手 c (周期の行) と手 d (重なった切り替え) の当たりの数え: python3 count_cd.py <並列> <一覧> → ../count_cd.jsonl (続きから)
1 問ずつ別のプロセス (240 秒まで)。c は読んだままの問題、d は HiGHS の前処理 (60 秒まで) の後で数える。"""
import sys, os, json, time, subprocess, collections
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.abspath(__file__)); W = os.path.dirname(os.path.dirname(D)); W = os.path.dirname(W); OUT = os.path.join(os.path.dirname(D), 'count_cd.jsonl')
def one_inproc(p):
    sys.path.insert(0, D); from lib import read, hpre, INF
    import numpy as np
    t0 = time.time(); m = read(f'{W}/.miplib_cache/{p}.mps.gz'); A = m['A'].tocsr(); I = m['I']; r = dict(p=p, n=int(A.shape[1]), m=int(A.shape[0]))
    # c: 非零 3 本、連続 2 本 (+α, −α)、整数 1 本
    Ts = collections.Counter(); nodes = set(); arcs = set()
    for i in range(A.shape[0]):
        s, e = A.indptr[i:i+2]
        if e - s != 3: continue
        js, vs = A.indices[s:e], A.data[s:e]; c = [k for k in range(3) if not I[js[k]]]; z = [k for k in range(3) if I[js[k]]]
        if len(c) != 2 or len(z) != 1 or vs[c[0]] != -vs[c[1]]: continue
        al = abs(vs[c[0]]); Ts[round(abs(vs[z[0]]) / al, 9)] += 1; nodes |= {int(js[c[0]]), int(js[c[1]])}; arcs.add((int(js[c[0]]), int(js[c[1]]), int(js[z[0]])))
    r['c_rows'] = sum(Ts.values()); r['c_T'] = [list(x) for x in Ts.most_common(3)]; r['c_cyc'] = len(arcs) - len(nodes) + (1 if arcs else 0); r['c_sec'] = round(time.time() - t0, 2)
    # d: HiGHS の前処理の後
    t1 = time.time(); q = hpre(m, time_limit=60.); A = q['A'].tocsr(); C = q['A'].tocsc(); n = A.shape[1]; key = collections.defaultdict(list); one = lambda i: q['rl'][i] == -INF or q['ru'][i] == INF
    # 行の鍵は (列, 係数) の足し算の hash (行の残り = 行全体 − 自分の項)。誤差なしの比べはせず、数えの目安
    MOD = (1 << 61) - 1; hc = lambda a, b: (hash((int(a), float(b))) % MOD)
    H = np.zeros(A.shape[0], dtype=object)
    for i in range(A.shape[0]):
        s, e = A.indptr[i:i+2]; H[i] = sum(hc(a, b) for a, b in zip(A.indices[s:e], A.data[s:e])) % MOD
    for j in range(n):
        if not (q['I'][j] and q['lb'][j] == 0 and q['ub'][j] == 1): continue
        rows = C.indices[C.indptr[j]:C.indptr[j+1]]; vals = C.data[C.indptr[j]:C.indptr[j+1]]
        if len(rows) == 0 or not all(one(i) for i in rows): continue
        k = []
        for i, v in zip(rows, vals):
            sg = 1.0 if q['rl'][i] == -INF else -1.0
            k.append((sg * v, sg * (q['ru'][i] if sg > 0 else q['rl'][i]), (H[i] - hc(j, v)) % MOD, sg))
        key[(tuple(sorted(k)), q['c'][j] > 0, q['c'][j] < 0)].append(j)
    g = [v for v in key.values() if len(v) > 1]
    r.update(d_groups=len(g), d_cols=sum(len(v) - 1 for v in g), d_bin=int((q['I'] & (q['lb'] == 0) & (q['ub'] == 1)).sum()), d_sec=round(time.time() - t1, 2))
    return r
if __name__ == '__main__':
    if sys.argv[1] == 'one': print(json.dumps(one_inproc(sys.argv[2]))); sys.exit()
    P = open(sys.argv[2]).read().split(); done = {json.loads(l)['p'] for l in open(OUT)} if os.path.exists(OUT) else set()
    P = sorted([p for p in P if p not in done], key=lambda p: os.path.getsize(f'{W}/.miplib_cache/{p}.mps.gz') if os.path.exists(f'{W}/.miplib_cache/{p}.mps.gz') else 1e18)
    def f(p):
        try:
            q = subprocess.run([sys.executable, __file__, 'one', p], capture_output=True, text=True, timeout=240); r = json.loads(q.stdout.strip().splitlines()[-1]) if q.returncode == 0 else dict(p=p, err=q.stderr[-200:])
        except Exception as e: r = dict(p=p, err=str(e)[:200])
        open(OUT, 'a').write(json.dumps(r) + '\n'); print(json.dumps(r)[:200], flush=True)
    with ThreadPoolExecutor(int(sys.argv[1])) as E: list(E.map(f, P))
