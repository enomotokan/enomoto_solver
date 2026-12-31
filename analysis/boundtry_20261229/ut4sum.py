"""13.2 節の集計: python3 ut4sum.py 出力.jsonl [b]。揺れの幅 w = max(2 つの種の |off − off2|, 相対 1e-4)、同じ種の既定 2 回の平均との差が w を越えたときだけ良い・悪い"""
import collections, json, math, sys
R = {(r["problem"], r["perm"], r["seed"], r["arm"]): r for r in map(json.loads, open(sys.argv[1]))}; ok = lambda r: r["status"] in ("optimal", "infeasible"); INF = float("inf")
print("誤り", sum("WRONG" in r for r in R.values()), "panic", sum(r["panic"] for r in R.values()), "crash", sum("crash" in r["status"] for r in R.values()), "走", len(R))
if sys.argv[2:] == ["b"]:
    L = []
    for x in ("x1", "q1", "q2"):
        P = [(R[k], R[*k[:3], "1"]) for k in R if k[1] == x and k[3] == "off" and (*k[:3], "1") in R]
        if P: L.append(math.exp(sum(math.log((b["time"] + 10) / (a["time"] + 10)) for a, b in P) / len(P))); print(x, len(P), "比", round(L[-1], 4), "解けた", sum(ok(a) for a, _ in P), "→", sum(ok(b) for _, b in P), "試した", sum(b["tries"] > 0 for _, b in P))
    if L: print("平均", round(sum(L) / len(L), 4))
    sys.exit()
def val(r, k, o, sg):
    if ok(r): return sg * (o if o is not None else r["objective"]) if k == "bound" else sg * r["objective"] if r["objective"] is not None else INF
    return (-INF if k == "bound" else INF) if r[k] is None else sg * r[k]
W = collections.Counter(); G = {}
for (n, x, s, a), r in R.items(): G.setdefault((n, x), {}).setdefault(s, {})[a] = r
for (n, x), T in G.items():
    T = {s: t for s, t in T.items() if len(t) == 3}
    if not T: continue
    A = [r for t in T.values() for r in t.values()]; sg = -1 if any(r["bound"] is not None and r["objective"] is not None and r["bound"] > r["objective"] + 1e-4 * abs(r["objective"]) for r in A) else 1; o = A[0]["opt"]
    for k, nm, d in (("bound", "下界", 1), ("objective", "解", -1)):
        V = {s: {a: val(r, k, None if o is None else sg * o, sg) for a, r in t.items()} for s, t in T.items()}
        w = max(INF if (abs(v["off"]) == INF) != (abs(v["off2"]) == INF) else 0.0 if v["off"] == v["off2"] else abs(v["off"] - v["off2"]) for v in V.values())
        for s, v in V.items():
            m = v["off"] if v["off"] == v["off2"] else (v["off"] + v["off2"]) / 2; e = 0.0 if v["1"] == m else d * (v["1"] - m)
            ww = max(w, 1e-4 * max(1e-2, abs(m) if abs(m) < INF else 0, abs(v["1"]) if abs(v["1"]) < INF else 0)); c = "良" if e > ww else "悪" if -e > ww else "同"; W[nm + c] += 1
            print(f"{n} s{s} {nm} {v['off']:.7g} {v['off2']:.7g} → {v['1']:.7g} 幅 {ww:.3g} {c}" + (f" | 試し {T[s]['1']['tries']} 当 {T[s]['1']['hits']} {T[s]['1']['secs']} 秒 最適 {o}" if k == "bound" else ""))
    for t in T.values():
        for a, r in t.items(): W["解けた " + a] += ok(r)
print(dict(W))
