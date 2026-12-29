"""手 A の一般形を数える: python3 codeeq.py 出力.jsonl LPの秒 [--write 置き場] 問題...
組 g = 高々 1 つだけ 1 になる 0-1 列の集まり (GUB の行の一部。1 本だけの列も組)。行の中の寄与 f_g = Σ_{j∈g} a_j x_j は、選んだ列の係数か 0 (何も選ばない)。
P_g(v) = [f_g = v] は x の 1 次式: v≠0 なら Σ_{a_j=v} x_j、v=0 なら 1 − Σ_{a_j≠0} x_j。
 eq2: 等式 f_g + f_h = b (整数・連続の中間列 I を 2 つの定義で挟む形も) → すべての v で P_g(v) = P_h(b − v)
 dec: 等式 f_g + Σ_r f_{h_r} = b で、右の組の選び方が和から 1 通りに決まる → P_{h_r}(w) = Σ_{v: v の分解で r の値が w} P_g(v)
 amb: 右の分解が 1 通りでない値があるとき → Σ_{v: 全部の分解で r の値が w} P_g(v) <= P_{h_r}(w) <= Σ_{v: どれかの分解で r の値が w} P_g(v)。鍵の組 g は 1 組ずつ全部試す
 le2: 不等式 f_g + f_h <= b → すべての t で Σ_{v>=t} P_g(v) <= Σ_{w<=b−t} P_h(w)
どれも元の行より多くを言うとき (2 本以上の別の式になるとき) だけ数える。根の LP を 元 / eq2+dec / 全部 で比べる。"""
import sys, collections, json, time, itertools
from mlib import *
def scan(h):
    a = arrays(h); n, m = a["n"], a["m"]; B = (a["integ"] == 1) & (a["lb"] > -1e-9) & (a["ub"] < 1 + 1e-9); R = rows_of(a); rl, ru = a["rl"], a["ru"]
    size = []; full = []; mem = collections.defaultdict(list)
    for i, (c, v) in enumerate(R):
        if len(c) >= 2 and B[c].all():
            q = v[0]; hi, lo = (ru[i] / q, rl[i] / q) if q > 0 else (rl[i] / q, ru[i] / q)
            if (v == q).all() and abs(hi - 1) < 1e-9:
                k = len(size); size.append(len(c)); full.append(abs(lo - 1) < 1e-9)
                for j in c.tolist(): mem[j].append(k)
    def groups(d, mx):
        """列→係数 を組に分ける。mx 組を越えたら None"""
        rest = {j: x for j, x in d.items() if abs(x) > 1e-12}; G = []; cnt = collections.Counter()
        for j in rest: cnt.update(mem.get(j, ()))
        while rest:
            if len(G) >= mx: return None
            best = max(((c, k) for k, c in cnt.items()), default=(0, -1))
            if best[0] < 2:
                if len(G) + len(rest) > mx: return None
                G += [(False, {j: x}) for j, x in rest.items()]; break
            k = best[1]; J = [j for j in rest if k in mem[j]]; w = {j: rest.pop(j) for j in J}
            for j in J: cnt.subtract(mem[j])
            G.append((full[k] and len(J) == size[k], w))
        return G
    def P(g):  # 値 → (列の係数, 定数)
        e, w = g; V = collections.defaultdict(list)
        for j, x in w.items(): V[x].append(j)
        r = {v: ({j: 1.0 for j in J}, 0.0) for v, J in V.items()}
        if not e: r[0.0] = ({j: -1.0 for j in w}, 1.0)
        return r
    rows = []; cnt = collections.Counter(); ex = {}
    def emit(kind, L, i):
        nonlocal rows
        rows += [(kind,) + q for q in L]; cnt[kind] += 1; cnt[kind + "_rows"] += len(L); cnt[kind + "_nz"] += sum(len(q[0]) for q in L); ex.setdefault(kind, int(i))
    def lin(A, C):  # Σ A − Σ C の 1 次式
        d = collections.defaultdict(float); k = 0.0
        for s, X in ((1, A), (-1, C)):
            for e, z in X:
                k += s * z
                for j, x in e.items(): d[j] += s * x
        return {j: x for j, x in d.items() if x}, k
    def key(vs, b): 
        s = max([1.0, abs(b)] + [abs(v) for v in vs]); return lambda v: round(v / s * 1e9)
    def equality(d, b, i):
        G = groups(d, 24)
        if not G or len(G) < 2: return
        G.sort(key=lambda g: -len(set(g[1].values()))); Q = [P(g) for g in G]; vals = [v for q in Q for v in q]; K = key(vals, b); L = []; two = len(G) == 2; amb = False
        for kg in range(1 if two else len(G)):  # 鍵の組 (2 組ならどちらでも同じ)
            O = [r for r in range(len(G)) if r != kg]; pr = 1
            for r in O: pr *= len(Q[r])
            if pr > 20000: cnt["dec_big"] += 1; continue
            dec = collections.defaultdict(list); need = {K(b - v) for v in Q[kg]}; K0 = K(0.0)
            for t in itertools.product(*[Q[r] for r in O]):
                z = K(sum(t))
                for e in (z - 1, z, z + 1):
                    if e in need: dec[e].append(t); break
            for v in Q[kg]:
                if K(b - v) not in dec: q, k = lin([Q[kg][v]], []); L.append((q, -k, -k))  # 相手にない値: 0
            for z_, r in enumerate(O):
                for w in Q[r]:
                    al = [Q[kg][v] for v in Q[kg] if dec.get(K(b - v)) and all(t[z_] == w for t in dec[K(b - v)])]; so = [Q[kg][v] for v in Q[kg] if any(t[z_] == w for t in dec.get(K(b - v), ()))]
                    if len(al) == len(so): q, k = lin([Q[r][w]], al); L.append((q, -k, -k)); continue
                    amb = True
                    if al: q, k = lin([Q[r][w]], al); L.append((q, -k, np.inf))
                    if len(so) < len(Q[kg]): q, k = lin([Q[r][w]], so); L.append((q, -np.inf, -k))
        L = [q for q in L if q[0]]
        if two and all(len(set(g[1].values())) == 1 for g in G): return  # 値が 1 種類ずつなら元の等式と同じ
        if len(L) > 1: emit("eq2" if two else "amb" if amb else "dec", L, i)
    def inequality(d, b, i):
        G = groups(d, 2)
        if not G or len(G) != 2: return
        p, q = P(G[0]), P(G[1]); K = key(list(p) + list(q), b); L = []; seen = set()
        for t in sorted(p):
            A = [p[v] for v in p if v >= t]; C = [q[w] for w in q if K(w) <= K(b - t)]; e, k = lin(A, C); s = (len(A), len(C))
            if s[1] in seen or len(C) == len(q): continue
            seen.add(s[1]); L.append((e, -np.inf, -k))
        if L and not (len(L) == 1 and len(L[0][0]) == len(d) and len(set(abs(x) for x in d.values())) == 1): emit("le2", L, i)
    defs = {}; midrows = 0
    for i, (c, v) in enumerate(R):
        if len(c) < 2: continue
        nb = np.where(~B[c])[0]; eq = rl[i] == ru[i]
        if len(nb) == 0:
            if (np.abs(v) == abs(v[0])).all() and (not eq or len(c) > 12): continue
            d = dict(zip(c.tolist(), v.tolist()))
            if eq: equality(d, ru[i], i)
            else:
                if np.isfinite(ru[i]): inequality(d, ru[i], i)
                if np.isfinite(rl[i]): inequality({j: -x for j, x in d.items()}, -rl[i], i)
        elif len(nb) == 1 and eq and len(c) > 2:
            I = int(c[nb[0]]); k = v[nb[0]]; D = {int(j): -x / k for q, (j, x) in enumerate(zip(c, v)) if q != nb[0]}, rl[i] / k
            defs.setdefault(I, []).append((D, i))
    cnt["mid"] = sum(len(z) > 1 for z in defs.values())
    for I, z in defs.items():
        z.sort(key=lambda q: len(q[0][0])); (d0, k0), _ = z[0]
        for (d1, k1), i in z[1:]:  # d1 x − d0 y = k0 − k1
            d = collections.defaultdict(float, d1)
            for j, x in d0.items(): d[j] -= x
            equality(dict(d), k0 - k1, i)
    return a, rows, cnt, ex
def add(h, rows):
    st = [0]; ix = []; vv = []
    for q in rows: ix += list(q[1].keys()); vv += list(q[1].values()); st.append(len(ix))
    if rows: h.addRows(len(rows), np.array([q[2] for q in rows]), np.array([q[3] for q in rows]), len(ix), np.array(st[:-1], dtype=np.int32), np.array(ix, dtype=np.int32), np.array(vv, dtype=float))
def lp(h, tl):
    h.setOptionValue("threads", 1); r = lpval(h, time_limit=tl); return r
if __name__ == "__main__":
    out, tl = sys.argv[1], float(sys.argv[2]); A = sys.argv[3:]; wd = None
    if A[0] == "--write": wd = A[1]; A = A[2:]
    S = json.load(open("../rel240g_20261228/solu.json"))
    for p in A:
        r = dict(p=p); t0 = time.time()
        try:
            a, rows, cnt, ex = scan(load(p)); r.update(n=int(a["n"]), m=int(a["m"]), nnz=len(a["v"]), scan=round(time.time() - t0, 1), **cnt, ex=ex, opt=S.get(p.split("/")[-1], {}).get("value"))
            if rows and tl > 0:
                r["lp0"] = lp(load(p), tl)
                for nm, ks in (("lpE", ("eq2", "dec", "amb")), ("lpA", ("eq2", "dec", "amb", "le2"))):
                    q = [x for x in rows if x[0] in ks]
                    if q and not (nm == "lpA" and len(q) == cnt["eq2_rows"] + cnt["dec_rows"] + cnt["amb_rows"]): h = load(p); add(h, q); r[nm] = lp(h, tl)
            if wd and rows: h = load(p); add(h, [x for x in rows if x[0] != "le2"]); h.writeModel(f"{wd}/{p}__eq.mps")
        except Exception as e: r["err"] = repr(e)[:300]
        open(out, "a").write(json.dumps(r, default=float) + "\n"); print(json.dumps(r, default=float), flush=True)
