"""240 問から順序づけの行の形を探す (前処理の前の行だけを見る)。使い方: python3 scan240.py > scan240.txt
  disj  : 3 項の行 (0-1 列 1 本 + 係数 ±a の 2 列) で両向きの弧がそろう対の数 (sms.rs の検出の対と同じ条件)、clq = 3 仕事以上の貪欲なクリークの数
  bigm  : ±a の 2 列 + 0-1 列 1 本以上の不等式の行 (対がそろわなくても数える)
  chain : z_t = z_{t-1} + Σ… の差分の行 (連続列 ±1 の 2 本 + 0-1 列、等式)。pair = 0-1 列のうち、2 本の鎖の行に逆の符号・同じ大きさで出るものの割合
  tidx  : 0-1 列のうち、≤ の行 (係数正) の続いた 3 行以上に同じ係数で出て、和 = 1 (≤ 1) の組にも入るものの割合 (足し上げた時間添字の形)
"""
import json, sys
import numpy as np, highspy
from pathlib import Path
from collections import defaultdict
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT / "scripts"))
import run_miplib_benchmark as rb
probs = json.load(open(ROOT / "analysis/rel240e_20261218/problems.json"))["all"]
OUT = Path(__file__).with_name("scan240.jsonl"); done = {json.loads(l)["p"] for l in open(OUT)} if OUT.exists() else set()
for p in probs:
    if p in done: continue
    try: f = rb.fetch(p, ROOT / ".miplib_cache")
    except Exception as e: print(p, "取れない", repr(e)[:80]); continue
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_; st = np.array(lp.a_matrix_.start_); ix = np.array(lp.a_matrix_.index_); va = np.array(lp.a_matrix_.value_)
    lo, up = np.array(lp.col_lower_), np.array(lp.col_upper_); rl, ru = np.array(lp.row_lower_), np.array(lp.row_upper_)
    integ = np.array([int(x) for x in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, int); B = (integ == 1) & (lo == 0) & (up == 1)
    col = np.repeat(np.arange(n), np.diff(st)); o = np.lexsort((col, ix)); rc, rv, ri = col[o], va[o], ix[o]; rs = np.searchsorted(ri, np.arange(m + 1))
    arcs, or2, bigm = {}, set(), 0; chain = {}; gub = np.zeros(n, bool); nb = np.bincount(ix, weights=B[col].astype(float), minlength=m); ln = np.diff(rs)
    for i in range(m):
        L = ln[i]; k = int(L - nb[i]); c, v = rc[rs[i]:rs[i + 1]], rv[rs[i]:rs[i + 1]]
        if k == 0:
            if ru[i] == 1 and (v == 1).all():
                if L >= 2: gub[c] = True
                if L == 2: or2.add((c[0], c[1], False))
            if L == 2 and rl[i] == 1 and (v == 1).all(): or2.add((c[0], c[1], True))
            continue
        if k != 2 or L < 3: continue
        b = B[c]; (u, w), (a1, a2) = c[~b], v[~b]
        if abs(a1 + a2) > 1e-9 * abs(a1): continue
        if rl[i] == ru[i]:
            chain[i] = (abs(a1), u, w)
            continue
        bigm += 1
        if L != 3: continue
        for sg, lh in ((1.0, rl[i]), (-1.0, -ru[i])):
            if not np.isfinite(lh): continue
            bb, mm = int(c[b][0]), sg * v[b][0]; c1 = sg * a1
            x, y, a = (u, w, c1) if c1 > 0 else (w, u, -c1)
            val, r = (False, lh) if mm >= 0 else (True, lh - mm); g = r / a
            if g > 0: arcs.setdefault((y, x), (bb, val, g))
    adj = defaultdict(set)
    for (v_, u_), (b1, v1, _) in arcs.items():
        if v_ < u_ and (u_, v_) in arcs:
            b2, v2, _ = arcs[u_, v_]
            if (b1 == b2 and v1 != v2) or (b1 != b2 and v1 == v2 and (min(b1, b2), max(b1, b2), v1) in or2): adj[u_].add(v_); adj[v_].add(u_)
    used, clq, big = set(), 0, 0
    for s in sorted(adj, key=lambda j: -len(adj[j])):
        if s in used: continue
        q = [s]
        for t in sorted(adj[s] - used, key=lambda j: -len(adj[j])):
            if all(t in adj[z] for z in q): q.append(t)
        if len(q) >= 3: clq += 1; used |= set(q); big = max(big, len(q))
    # 差分の鎖: 0-1 列が 2 本の鎖の行に逆の寄与 (a1 で割って z_t の側にそろえる)
    pair = 0; cb = defaultdict(list)
    for i in chain:
        for j, v in zip(rc[rs[i]:rs[i + 1]], rv[rs[i]:rs[i + 1]]):
            if B[j]: cb[j].append(v)
    pair = sum(1 for v in cb.values() if len(v) == 2 and v[0] == -v[1])
    # 足し上げた時間添字: ≤ の行で係数正の 0-1 列だけ。列ごとに続いた行番号の列
    cap = (nb == ln) & np.isfinite(ru) & ~np.isfinite(rl) & (ln >= 3); t3 = 0
    for j in np.nonzero(gub)[0]:
        s, e = st[j], st[j + 1]; q = cap[ix[s:e]] & (va[s:e] > 0)
        if q.sum() < 3: continue
        rr = np.sort(ix[s:e][q]); 
        g = np.split(rr, np.nonzero(np.diff(rr) != 1)[0] + 1)
        if max(map(len, g)) >= 3: t3 += 1
    nB = max(1, int(B.sum()))
    r = dict(p=p, n=n, m=m, nB=nB, disj=sum(map(len, adj.values())) // 2, clq=clq, big=big, bigm=bigm, chain=len(chain), pair=round(pair / nB, 3), tidx=round(t3 / nB, 3))
    open(OUT, "a").write(json.dumps(r) + "\n")
print("名前 行 列 | disj clq 最大 | bigm | chain pair | tidx")
for l in open(OUT):
    r = json.loads(l)
    if r["disj"] or r["bigm"] >= 20 or r["pair"] > 0.1 or r["tidx"] > 0.2: print(r["p"], r["m"], r["n"], "|", r["disj"], r["clq"], r["big"], "|", r["bigm"], "|", r["chain"], r["pair"], "|", r["tidx"])
