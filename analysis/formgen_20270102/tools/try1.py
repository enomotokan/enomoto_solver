"""1 問の試し: python3 try1.py 作業所 問題 手 [lp|root] [秒] → 1 行の JSON。lp = HiGHS の前処理の後の LP から、root = 根の終わりの LP から (rootdump.py)。
手は g1・g2 を , で並べる (1 回ごとに全部から行を集める)。伸び = (値 − 始め) ÷ (最適 − 始め)。"""
import json, os, sys, time
from pathlib import Path
T = Path(__file__).resolve().parent; sys.path.insert(0, str(T)); R = T.parents[2]
from g1 import *
def opt(p):
    for l in open(R / "analysis/coll2017_20261219/raw/miplib2017-v38.solu"):
        t = l.split()
        if len(t) > 2 and t[1] == p and t[0] in ("=opt=", "=best="): return float(t[2])
def start(W, p, at):
    if at in ("root", "pre"):
        m = read(f"{W}/root/{p}.pre.mps"); l = read(f"{W}/root/{p}.lp.mps")
        if len(l['c']) != len(m['c']):                          # 固定された列は解く直前に外される (FINALDROP)
            k = m['lb'] < m['ub']; fx = m['A'][:, ~k] @ m['lb'][~k]; m['off'] += float(m['c'][~k] @ m['lb'][~k]); m['rl'] = m['rl'] - fx; m['ru'] = m['ru'] - fx; m['A'] = m['A'][:, k]
            for q in ('c', 'lb', 'ub', 'I'): m[q] = m[q][k]
            m['cn'] = [c for c, a in zip(m['cn'], k) if a]
            if len(l['c']) != len(m['c']): raise SystemExit(f"{p}: 列の数が違う {len(m['c'])} {len(l['c'])}")
        if not np.allclose(l['c'], m['c'], rtol=1e-9): raise SystemExit(f"{p}: 費用が違う")
        lo, up = np.maximum(m['lb'], l['lb']), np.minimum(m['ub'], l['ub'])
        m['lb'], m['ub'] = lo, up
        if at == 'pre': return m, dict(m)                          # 当方の前処理の後、カットなし
        l['off'] = m['off']; l['lb'], l['ub'] = lo.copy(), up.copy(); return m, l
    m = hpre(read(f"{W}/mps/{p}.mps.gz"), time_limit=60.); return m, dict(m)
def sel(c, x, k):
    """破れの大きい順に、平行なもの (余弦 > 0.95) を除いて採る"""
    out = []; c = sorted(c, key=lambda r: -r[2]); nz = []
    for r, b, v in c:
        n = sum(a * a for a in r.values()) ** .5; ok = True
        for q, nq in nz[-300:]:
            if len(q) < len(r): d = sum(a * r.get(j, 0) for j, a in q.items())
            else: d = sum(a * q.get(j, 0) for j, a in r.items())
            if d > .95 * n * nq: ok = False; break
        if ok: out.append((r, b)); nz.append((r, n))
        if len(out) >= k: break
    return out
def addb(h, G, E, lim, nzx):
    """写しの形を足す (非零の合計が lim まで)"""
    lo = []; up = []; R = []; n0 = h.getNumCol()
    for k, _, c, r in sorted(((sum(len(a) + len(b) for a, b, _, _ in r), i, c, r) for i, (c, r) in enumerate(map(G.block, E))), key=lambda t: t[:2]):
        if nzx[0] + k > lim: G.stat['skip_block'] += 1; continue
        nzx[0] += k; o = n0 + len(lo); lo += [a for a, _ in c]; up += [b for _, b in c]; R += [({**{j: v for j, v in a.items() if v}, **{o + j: v for j, v in b.items() if v}}, l, u) for a, b, l, u in r]
    if not lo: return
    k = len(lo); z = np.zeros(0, np.int32); h.addCols(k, np.zeros(k), np.array(lo), np.array(up), 0, np.zeros(k, np.int32), z, np.zeros(0)); st = np.cumsum([0] + [len(r) for r, _, _ in R])[:-1].astype(np.int32)
    h.addRows(len(R), np.array([l for _, l, _ in R], float), np.array([u for _, _, u in R], float), int(sum(len(r) for r, _, _ in R)), st, np.array([j for r, _, _ in R for j in r], np.int32), np.array([v for r, _, _ in R for v in r.values()], float))
def run(W, p, hands, at="lp", tl=40.):
    m, l = start(W, p, at); t0 = time.time(); h = quiet(time_limit=float(tl)); q = dict(l); q['I'] = np.zeros(len(l['c']), bool); h.passModel(toh(q)); h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: return dict(p=p, at=at, err="LP が終わらない")
    sg = -1 if m['sense'] == highspy.ObjSense.kMaximize else 1; obj = lambda: h.getInfo().objective_function_value; z0 = z = obj(); tr = [z0]; G = []; t1 = time.time()
    if "g1" in hands: G.append(G1(m, tl / 4))
    if "g1x" in hands: G.insert(0, G1(m, tl / 4)); G[0].ext = True
    if "g2" in hands: from g2 import G2; G.append(G2(m))
    tdet = time.time() - t1; added = 0; why = "rounds"; seen = set(); nzx = [0]; lim = max(float(os.environ.get('LIM', 600000)), 3 * m['A'].nnz); dead = time.time() + tl; lpit = max(.5, time.time() - t0); stall = 0
    for it in range(200):
        x = np.array(h.getSolution().col_value)[:len(l['c'])]; du = np.array(h.getSolution().row_dual); c = [r for g in G for r in g.cuts(x, min(dead, time.time() + tl / 3))]
        if not c: why = "破れなし" if time.time() < dead else "秒"; break
        E = [r for r in c if isinstance(r[1], tuple)]; c = sel([r for r in c if not isinstance(r[1], tuple)], x, max(50, len(x) // 5)); E and addb(h, G[0], [e for e in E if e not in seen], lim - nzx[0], nzx); added += len(E)
        if E and not any(e not in seen for e in E) and not c: why = "写しは全部足した"; break
        seen |= set(E)
        for r, b in c: k = sorted(r); h.addRow(float(b), INF, len(k), np.array(k, np.int32), np.array([r[j] for j in k]))
        h.setOptionValue("time_limit", h.getRunTime() + tl); h.run()
        if h.getModelStatus() != highspy.HighsModelStatus.kOptimal: why = "LP " + h.modelStatusToString(h.getModelStatus()); break
        added += len(c); zn = obj(); stall = stall + 1 if sg * (zn - z) < 1e-4 * max(1e-9, abs(zn - z0), 1e-3 * abs(zn)) else 0; z = zn; tr.append(z)
        if stall >= 12: why = "停滞"; break
        if time.time() > dead: why = "秒"; break
    o = opt(p); gap = None if o is None else sg * (o - z0)
    return dict(p=p, at=at, h=hands, z0=z0, z=z, opt=o, gain=None if not gap or gap < 1e-9 * max(1, abs(o)) else round(sg * (z - z0) / gap, 4), over=bool(o is not None and sg * (z - o) > 1e-6 * max(1, abs(o))), rows=added, rounds=len(tr) - 1, why=why, det=round(tdet, 2), sec=round(time.time() - t1, 1), nzx=nzx[0], nsel=getattr(G[0], 'nsel', None), st={k: v for g in G for k, v in g.stat.items()})
if __name__ == "__main__": print(json.dumps(run(sys.argv[1], sys.argv[2], sys.argv[3].split(","), sys.argv[4] if len(sys.argv) > 4 else "lp", float(sys.argv[5]) if len(sys.argv) > 5 else 40.), ensure_ascii=False))
