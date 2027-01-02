"""数え: 「ちょうど 1 つ」の等式 Σ_S x = 1 を使った行の最小・最大の活動量で、列の境界がどれだけ締まるか (元の MPS、行ごとの伝播を先に止まるまで回した後の分だけ)。
python3 eqact.py <出力.jsonl> <1 問の秒> <問題の一覧のファイル>
行の下側の活動量 = Σ_組 min_{k∈S} a_k (S の列が行に無ければ 0) + 残りの列の最小。組は行の中で重ならないように、得の大きい順に取る。両向き (≤・≥) を見る。
境界を締めるのは組に入らない列だけ。1 巡の後にふつうの伝播を回して、最後の境界を、ふつうの伝播だけの境界と比べる。"""
import json, sys, time; from pathlib import Path
W = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(W / "analysis/presgap_20270102/tools")); import lib, numpy as np
out, TL, P = Path(sys.argv[1]), float(sys.argv[2]), Path(sys.argv[3]).read_text().split()
def prop(A, rl, ru, lb, ub, I, rounds=20):
    """ふつうの行ごとの伝播 (全部の行をまとめて)。有限な活動量の行だけ"""
    r = np.repeat(np.arange(A.shape[0]), np.diff(A.indptr)); j, a = A.indices, A.data
    for _ in range(rounds):
        lo = np.where(a > 0, a * lb[j], a * ub[j]); hi = np.where(a > 0, a * ub[j], a * lb[j]); L0, U0 = lb.copy(), ub.copy()
        for act, rhs, s in ((lo, ru, 1), (hi, rl, -1)):  # s=1: Σ <= ru、s=-1: Σ >= rl
            inf = ~np.isfinite(act); ni = np.bincount(r, inf, A.shape[0]); S = np.bincount(r, np.where(inf, 0, act), A.shape[0])
            ok = np.isfinite(rhs[r]) & (ni[r] - inf == 0); t = (rhs[r] - (S[r] - np.where(inf, 0, act))) / a; t = np.where(ok, t, np.nan); up = ok & ((a > 0) == (s > 0)); dn = ok & ~up
            nu, nl = ub.copy(), lb.copy(); np.minimum.at(nu, j[up], t[up]); np.maximum.at(nl, j[dn], t[dn])
            nu = np.where(I, np.floor(nu + 1e-6), nu); nl = np.where(I, np.ceil(nl - 1e-6), nl); e = 1e-7 * np.maximum(1, np.abs(np.where(np.isfinite(nu), nu, 0)))
            ub = np.where(nu < ub - e, nu, ub); lb = np.where(nl > lb + e, nl, lb)
        if (lb == L0).all() and (ub == U0).all(): break
    return lb, ub
def run(p):
    t0 = time.time(); m = lib.read(str(W / f".miplib_cache/{p}.mps")); A = m["A"].tocsr(); A.sort_indices(); I = m["I"]; big = lambda v: np.where(np.abs(v) >= 1e20, np.sign(v) * np.inf, v)
    rl, ru, lb, ub = map(big, (m["rl"], m["ru"], m["lb"], m["ub"])); lb = np.where(I, np.ceil(lb - 1e-6), lb); ub = np.where(I, np.floor(ub + 1e-6), ub)
    with np.errstate(all="ignore"):
        lb, ub = prop(A, rl, ru, lb, ub, I); B = I & (lb == 0) & (ub == 1); t1 = time.time(); G = []; of = [[] for _ in range(A.shape[1])]
        for i in np.nonzero((rl == ru) & (np.diff(A.indptr) > 1))[0]:
            s, e = A.indptr[i:i + 2]; J = A.indices[s:e]; v = A.data[s:e]
            fr = lb[J] < ub[J]; c = rl[i] - (v[~fr] * lb[J[~fr]]).sum(); J, v = J[fr], v[fr]
            if len(J) > 1 and B[J].all() and v[0] != 0 and (v == v[0]).all() and abs(c / v[0] - 1) < 1e-9:
                for j in J: of[j].append(len(G))
                G.append(J)
        r = dict(p=p, groups=len(G)); L, U = lb.copy(), ub.copy(); hit = 0; isg = B & np.array([bool(o) for o in of])
        for i in range(A.shape[0]) if G else ():
            if i % 256 == 0 and time.time() - t1 > TL: r["cut"] = round(i / A.shape[0], 3); break
            s, e = A.indptr[i:i + 2]; J, v = A.indices[s:e], A.data[s:e]; q = isg[J]
            if q.sum() < 2 or (q.all() and rl[i] == ru[i]): continue
            C = {}
            for j, x in zip(J[q].tolist(), v[q].tolist()):
                for g in of[j]: C.setdefault(g, []).append((j, x))
            for sg, rhs in ((1, ru[i]), (-1, -rl[i])):  # sg*a x <= rhs
                if not np.isfinite(rhs): continue
                a = sg * v; act = np.where(a > 0, a * lb[J], a * ub[J]); inf = ~np.isfinite(act); k = inf.sum()
                if k > 1: continue
                cand = []
                for g, z in C.items():
                    y = [sg * x for _, x in z]; mn = min(y) if len(z) == len(G[g]) else min(min(y), 0.0); w = mn - sum(min(x, 0.0) for x in y)
                    if w > 1e-9: cand.append((w, g, mn))
                if not cand: continue
                used, gain = set(), 0.0
                for w, g, mn in sorted(cand, reverse=True):
                    S = [j for j, _ in C[g]]
                    if used.isdisjoint(S): used.update(S); gain += w
                sl = rhs - act[~inf].sum() - gain; hit += 1
                for j, x, ac, f in zip(J.tolist(), a.tolist(), act.tolist(), inf.tolist()):
                    if j in used or lb[j] == ub[j] or (k and not f): continue
                    t = (sl + (0 if f else ac)) / x
                    if x > 0: t = np.floor(t + 1e-6) if I[j] else t; U[j] = min(U[j], t)
                    else: t = np.ceil(t - 1e-6) if I[j] else t; L[j] = max(L[j], t)
        L2, U2 = prop(A, rl, ru, L, U, I); w = np.where(np.isfinite(ub - lb), ub - lb, np.inf); e = 1e-6 * np.maximum(1, np.where(np.isfinite(w), w, 1)); T = (L2 > lb + e) | (U2 < ub - e)
        r |= dict(rows=hit, cont=int((T & ~I).sum()), gen=int((T & I & ~B).sum()), fix01=int((T & B).sum()), obj=[(m["cn"][j], float(lb[j]), float(ub[j]), float(L2[j]), float(U2[j])) for j in np.nonzero(T & (m["c"] != 0))[0][:3]], nobj=int((T & (m["c"] != 0)).sum()), bad=int((L2 > U2 + 1e-6 * np.maximum(1, abs(L2))).sum()), n=A.shape[1], m=A.shape[0], prop_s=round(t1 - t0, 1), s=round(time.time() - t1, 1))
    return r
done = {json.loads(l)["p"] for l in open(out)} if out.exists() else set()
for p in P:
    if p in done: continue
    try: r = run(p)
    except Exception as x: r = dict(p=p, err=repr(x)[:200])
    r = json.loads(json.dumps(r).replace("Infinity", "1e999")) if False else r
    open(out, "a").write(json.dumps(r) + "\n"); print(r, flush=True)
