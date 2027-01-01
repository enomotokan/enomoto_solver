"""13.2 節の集計: python3 ut4sum.py 出力.jsonl [b|b2|c2]。揺れの幅 w = max(2 つの種の |off − off2|, 相対 1e-4)、同じ種の既定 2 回の平均との差が w を越えたときだけ良い・悪い"""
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
if sys.argv[2:] == ["b2"]:   # 13.7 節: 動かない問題の比は 1 (P58 で割る)
    E, C2 = {}, {}; K = [k[:3] for k in R if k[3] == "off" and all((*k[:3], a) in R for a in ("1", "off2"))]; lt = lambda k, a: math.log(R[*k, a]["time"] + 10)
    for k in K: E[k] = lt(k, "1") - (lt(k, "off") + lt(k, "off2")) / 2; C2[k] = lt(k, "off2") - lt(k, "off")
    X = sorted({k[1] for k in K}); N = 58 * len(X)
    for x in X: print(x, sum(k[1] == x for k in K), "問 試作 ÷ 既定", round(math.exp(sum(E[k] for k in K if k[1] == x) / 58), 4), "既定 2 ÷ 既定 1", round(math.exp(sum(C2[k] for k in K if k[1] == x) / 58), 4), "解けた", *(f"{a} {sum(ok(R[*k, a]) for k in K if k[1] == x)}" for a in ("off", "off2", "1")), "試した", sum(R[*k, "1"]["tries"] > 0 for k in K if k[1] == x))
    if X: print("平均", round(math.exp(sum(E.values()) / N), 4), "対照", round(math.exp(sum(C2.values()) / N), 4), "揺れの幅 (2 倍)", round(math.exp(2 * math.sqrt(0.75 * sum(d * d for d in C2.values())) / N), 4))
    sys.exit()
if sys.argv[2:] == ["c2"]: R = {(n, "-", x, a): r for (n, x, s, a), r in R.items()}   # 2 つの並びを、2 つの種と同じに扱う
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
