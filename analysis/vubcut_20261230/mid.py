"""P58 の途中のまとめ: 両腕そろった組だけ。python3 -B mid.py 腕 出力... (並びごとに 済み/全部、(秒+10) の比と 95% の幅 (対数の t)、解けた数、1.3 倍以上、解けない組、同じ動き、食い違い)"""
import json, math, sys
arm = sys.argv[1]; T = lambda n: 1.96 + 2.4 / max(n - 1, 1)
for f in sys.argv[2:]:
    D = {}; L = [json.loads(x) for x in open(f)]
    for d in L: D[d["p"], d["v"], d["s"], d["a"]] = d
    print("#", f, "行", len(L), "秒の合計", round(sum(d.get("time") or 0 for d in L)), "状態", {s: sum(d["status"] == s for d in L) for s in {d["status"] for d in L}})
    def pr(name, Q):
        if not Q: return
        ok = lambda d: d["status"] in ("optimal", "infeasible")
        r = [math.log((b["time"] + 10) / (a["time"] + 10)) for a, b in Q if a.get("time") and b.get("time")]; m = sum(r) / len(r)
        h = T(len(r)) * math.sqrt(sum((x - m) ** 2 for x in r) / max(len(r) - 1, 1) / len(r))
        same = sum(a.get("nodes") == b.get("nodes") and a.get("tk") == b.get("tk") for a, b in Q)
        print(f"{name}: 組 {len(Q)}/58 比 {math.exp(m):.3f} [{math.exp(m-h):.3f}, {math.exp(m+h):.3f}] 解けた {sum(ok(a) for a,_ in Q)} → {sum(ok(b) for _,b in Q)} 同じ動き {same}")
    A = []
    for v in ("x1", "q1", "q2"):
        Q = [(d, D[k[:3] + (arm,)]) for k, d in D.items() if k[1] == v and k[3] == "-" and k[:3] + (arm,) in D]; A += Q; pr(v, Q)
    pr("計", A)
    for a, b in A:
        ta, tb = a.get("time"), b.get("time"); n = a["p"] + " " + a["v"]; oa, ob = a["status"], b["status"]
        z = a.get("nodes") == b.get("nodes") and a.get("tk") == b.get("tk")
        if ta and tb and max(ta, tb) / min(ta, tb) >= 1.3 and max(ta, tb) > 1: print("  1.3倍", n, "速い" if tb < ta else "遅い", f"{ta:.1f} → {tb:.1f} 比 {tb/ta:.2f} 節点 {a['nodes']} → {b['nodes']}", oa, ob, "同じ動き" if z else "")
        if not (oa == ob == "optimal"): print("  未解決", n, oa, ob, f"下界 {a.get('bound')} → {b.get('bound')} 解 {a.get('objective')} → {b.get('objective')}", "同じ動き" if z else "")
        elif abs(a["objective"] - b["objective"]) > 2e-4 * max(1, abs(a["objective"])): print("  食い違い", n, a["objective"], b["objective"])
