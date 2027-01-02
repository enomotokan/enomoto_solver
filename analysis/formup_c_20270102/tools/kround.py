# 手 k の丸め (SPEC_kround.md) の Python 版: HiGHS の前処理の後の形で、可変上限の表 → 行の置き換え → δ で丸め → LP で破れる行を足す (数回)
# python3 kround.py MPS の置き場 問題 [回数] → 1 行の json を標準出力へ
import sys, json, time, numpy as np, scipy.sparse as sp
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'presgap_20270102/tools'))
from lib import *
def vubs(p):
    R = p['A'].tocsr(); I = p['I']; lo, up = p['lb'], p['ub']; n = R.shape[1]
    binc = lambda j: I[j] and lo[j] == 0 and up[j] == 1
    cap = np.full(n, np.inf); vub = [None] * n; grp = []
    for i in range(R.shape[0]):
        cs = R.indices[R.indptr[i]:R.indptr[i+1]]; d = R.data[R.indptr[i]:R.indptr[i+1]]
        for sg, side in ((1, p['ru'][i]), (-1, -p['rl'][i])):
            if side != 0: continue
            upc = sg * d > 0
            if not all(lo[cs] == 0) or not all(upc | (I[cs] == 1)): continue
            if not (any(upc & ~np.array([binc(j) for j in cs])) and any(~upc)): continue
            q = [(j, -sg * a) for j, a in zip(cs, d) if sg * a < 0]; s = sum(t[1] for t in q); used = False
            for j, a in zip(cs, d):
                a = sg * a
                if a > 0 and not binc(j) and s / a < cap[j]: cap[j] = s / a; vub[j] = (len(grp), a); used = True
            if used: grp.append(q)
    return vub, grp
def expand(p, vub, grp, i, sg):
    R = p['A'].tocsr(); I = p['I']; lo, up = p['lb'], p['ub']
    cs = R.indices[R.indptr[i]:R.indptr[i+1]]; d = R.data[R.indptr[i]:R.indptr[i+1]]
    b = p['rl'][i] if sg > 0 else -p['ru'][i]
    if not np.isfinite(b): return None
    w = {}; mag = abs(b)
    for j, a in zip(cs, d):
        a = sg * a
        free = I[j] and lo[j] == 0 and (up[j] == 1 or vub[j] is None)
        if a > 0 and free: w[j] = w.get(j, 0) + a; mag += a
        elif a > 0 and lo[j] == 0 and vub[j] is not None:
            g, dd = vub[j]
            for k, u in grp[g]: w[k] = w.get(k, 0) + a * u / dd; mag += a * u / dd
        else:
            t = a * (up[j] if a > 0 else lo[j])
            if not np.isfinite(t): return None
            b -= t; mag += abs(t)
    b -= 1e-12 * mag
    if b <= 1e-9 * mag or len(w) < 2: return None
    return {j: min(v, b) for j, v in w.items()}, b
def rounded(w, b, x):
    best = None
    vals = sorted(set(np.round(list(w.values()), 12)), reverse=True)[:4] + [b]
    def up_(v): r = np.round(v); return r if abs(v - r) <= 1e-9 * max(1, abs(v)) else np.ceil(v)
    base = (b - sum(a * x[j] for j, a in w.items())) / max(1, b)
    for dl in vals:
        if dl <= 0: continue
        c = {j: up_(a / dl) for j, a in w.items()}; rb = up_(b / dl)
        if rb == b / dl: continue
        v = (rb - sum(a * x[j] for j, a in c.items())) / max(1, rb)
        if v > 1e-6 and v > base and (best is None or v > best[0]): best = (v, c, rb)
    return best
def addrows(p, rows):
    A = p['A'].tocsc(); n = A.shape[1]; r = []; c = []; v = []; lo = []
    for q, (cc, rb) in enumerate(rows):
        for j, a in cc.items(): r.append(q); c.append(j); v.append(a)
        lo.append(rb)
    B = sp.csc_matrix((v, (r, c)), shape=(len(rows), n)); m2 = dict(p)
    m2['A'] = sp.vstack([A, B]).tocsc(); m2['rl'] = np.r_[p['rl'], lo]; m2['ru'] = np.r_[p['ru'], np.full(len(rows), np.inf)]
    m2['rn'] = list(p['rn']) + [f'KR{q}' for q in range(len(rows))]; return m2
if __name__ == '__main__':
    M, name = sys.argv[1], sys.argv[2]; rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 5; t0 = time.time()
    m = read(f'{M}/{name}.mps.gz'); p = hpre(m)
    vub, grp = vubs(p); cand = []
    for i in range(p['A'].shape[0]):
        for sg in (1, -1):
            e = expand(p, vub, grp, i, sg)
            if e: cand.append(e)
    lp0 = lp(p, tl=120); x = lp0[2]; v0 = lp0[0]; p2 = p; tot = 0; v = v0
    for it in range(rounds):
        new = [(r[1], r[2]) for w, b in cand if (r := rounded(w, b, x))]
        if not new or time.time() - t0 > 60: break
        p2 = addrows(p2, new); tot += len(new); s = lp(p2, tl=120); x = s[2]; v = s[0]
    print(json.dumps(dict(p=name, vub=sum(1 for t in vub if t), cand=len(cand), rows=tot, lp0=v0, lp1=v, sec=round(time.time() - t0, 1)), ensure_ascii=False))
    if len(sys.argv) > 4: write(p2, sys.argv[4] + '_kr.mps'); write(p, sys.argv[4] + '_hp.mps')
