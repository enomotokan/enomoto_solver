"""VI が固定した列の 1 つについて、反対の値を仮定してから矛盾までの短い説明を作る。python3 vi_example.py 置き場所 vi.so 問題"""
import os, sys
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "vi_why.py")).read(); src = src[:src.index("init(E, IB); probe(")]; exec(compile(src, "vi_why.py", "exec"))
init(E, IB); adj, imp, byc, rows, cr = {}, {}, {}, [(cl[k], vl[k], rhs[k]) for k in range(len(rhs) - 1)], {}
for x, y in E: adj.setdefault(x, []).append(y); adj.setdefault(y, []).append(x)
for j, lit, up, bd in IB: imp.setdefault(lit, []).append((j, up, bd)); byc.setdefault(j, []).append((lit, up, bd))
for k, (c, _, _) in enumerate(rows):
    for j in c: cr.setdefault(int(j), []).append(k)
ok, L, U, _ = run(l0, u0, np.zeros(0, int), 0)
def trace(q, v):
    x, y = L.copy(), U.copy(); log = [((q, None), v, "仮定", [])]; last = {}; x[q] = y[q] = v; last[q, 0] = last[q, 1] = 0; Q = [q]; seen = set()
    def st(j, up, b, why, dep):
        if I[j]: b = np.floor(b + 1e-6) if up else np.ceil(b - 1e-6)
        if (up and b >= y[j] - 1e-6) or (not up and b <= x[j] + 1e-6): return False
        log.append(((j, up), float(b), why, sorted(set(dep)))); 
        if up: y[j] = b
        else: x[j] = b
        last[j, int(up)] = len(log) - 1; Q.append(j); 
        if x[j] > y[j] + 1e-6: log.append((None, 0, f"x{j} の下限 > 上限", sorted({last[j, s] for s in (0, 1) if (j, s) in last}))); return True
        return False
    h = 0
    while h < len(Q) and len(log) < 4000:
        j = Q[h]; h += 1
        if B[j] and x[j] == y[j]:
            lit = 2 * j + (0 if x[j] == 1 else 1); d = [last[j, s] for s in (0, 1) if (j, s) in last]
            for k in adj.get(lit, ()):
                if st(k // 2, not (k & 1), k & 1, f"衝突の組 (x{j} と x{k // 2})", d): return log
            for kk, up, bd in imp.get(lit, ()):
                if st(kk, bool(up), bd, f"含意 (x{j}={x[j]:.0f} ⇒ x{kk} {'≤' if up else '≥'} {bd:g})", d): return log
        for lit, up, bd in byc.get(j, ()):
            if (x[j] > bd + 1e-6) if up else (y[j] < bd - 1e-6):
                if st(lit // 2, not (lit & 1), lit & 1, f"含意の対偶 (x{lit // 2}={1 - (lit & 1)} ⇒ x{j} {'≤' if up else '≥'} {bd:g})", [last[j, 0 if up else 1]] if (j, 0 if up else 1) in last else []): return log
        for k in cr.get(j, ()):
            c, w, r = rows[k]; act = np.where(w > 0, x[c], y[c]); m = float(w @ act); dep = {int(z): last[int(z), 0 if a_ > 0 else 1] for z, a_ in zip(c, w) if (int(z), 0 if a_ > 0 else 1) in last}
            if m > r + 1e-6 * max(1, abs(r)): log.append((None, 0, f"行 {k} が破れる: 最小活動量 {m:g} > {r:g} (長さ {len(c)})", sorted(set(dep.values())))); return log
            for z, a_ in zip(c, w):
                z = int(z)
                if x[z] == y[z]: continue
                b = (r - (m - a_ * (x[z] if a_ > 0 else y[z]))) / a_
                if st(z, bool(a_ > 0), b, f"行 {k} (長さ {len(c)})", [d for zz, d in dep.items() if zz != z]): return log
    return None
best = None; n1 = 0
for q in np.flatnonzero(VF):
    t = trace(int(q), 1 - a[q])
    if not t: continue
    n1 += 1; need = set(); stk = [len(t) - 1]
    while stk:
        i = stk.pop()
        if i in need: continue
        need.add(i); stk += t[i][3]
    if best is None or len(need) < len(best[1]): best = (q, sorted(need), t)
print("1 段で矛盾まで行く列", n1); q, nd, t = best
for i in nd:
    k, v, why, dep = t[i]; nm = "矛盾" if k is None else f"x{k[0]} = {v:g}" if k[1] is None else f"x{k[0]} {'≤' if k[1] else '≥'} {v:g}"; print(f"[{i}] {nm}  ← {why} {dep}")
js = {int(z) for i in nd if t[i][0] for z in [t[i][0][0]]}
import re
for i in nd:
    for r in map(int, re.findall(r"行 (\d+)", t[i][2])): c, w, b = rows[r]; print("行", r, " + ".join(f"{a_:g} x{z}[{L[z]:g},{U[z]:g}]" for z, a_ in list(zip(c, w))[:12]), "..." if len(c) > 12 else "", "≤", b)
