"""res_ab・res_idle・res_par の集計: python3 agg.py
空いた台どうし・8 並列と空いた台で、(節点数, 反復) と節点数が一致する割合を既定 (def) と Q (q) で並べる。基準は idle0。"""
import json, math
from collections import Counter
L = lambda f: {(r["tag"], r["problem"]): r["result"] for r in map(json.loads, open(f))}
A = L("res_ab.jsonl"); X = {**L("res_idle.jsonl"), **L("res_par.jsonl")}
P = sorted({p for _, p in X})
it = lambda r: r.get("lp_iterations", r.get("iterations", r.get("simplex_iterations")))
print("問題", len(P), "鍵の例", sorted(next(iter(X.values())))[:40])
print("終わり方", Counter((t, r["status"]) for (t, p), r in X.items()))
for a in ("def", "q"):
    for lab, tg in (("空いた台 (idle1)", ["idle1"]), ("ab", ["ab"]), ("8 並列", ["par0", "par1", "par2"])):
        n = m = mi = 0; bad = Counter()
        for p in P:
            b = X["idle0_" + a, p]
            for t in tg:
                r = A["rc_" + a, p] if t == "ab" else X[f"{t}_{a}", p]
                n += 1; e = r["nodes"] == b["nodes"]; m += e; e2 = e and it(r) == it(b); mi += e2
                if not e2: bad[p] += 1
        print(a, lab, f"節点 {m}/{n} = {m/n:.3f}、節点と反復 {mi}/{n} = {mi/n:.3f}", dict(bad))
print("8 並列で 3 本とも節点が idle0 と同じ問題:", {a: sum(all(X[f"par{k}_{a}", p]["nodes"] == X["idle0_" + a, p]["nodes"] for k in range(3)) for p in P) for a in ("def", "q")})
for lab, g in (("idle", ["idle0", "idle1"]), ("par", ["par0", "par1", "par2"])):
    v = [sum(math.log(X[f"{t}_q", p]["time"] / X[f"{t}_def", p]["time"]) for t in g) / len(g) for p in P]
    print(lab, "秒の比 q/def", round(math.exp(sum(v) / len(v)), 4))
O = {p: {r["objective"] for (t, q), r in X.items() if q == p} for p in P}
print("目的値の幅", {p: v for p, v in O.items() if max(v) - min(v) > 1e-4 * max(1, abs(max(v)))})
for p in ("roll3000",): print(p, {t: (r["status"], round(r["time"], 1), r["nodes"]) for (t, q), r in sorted(X.items()) if q == p})
