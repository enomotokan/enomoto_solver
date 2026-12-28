"""HELD の直しの P58 4T (×1・q1・q2) の比べと、区切りの表: python3 cmp_hold.py"""
import json, math
R = {}
for l in open("res_hold_4t.jsonl"):
    r = json.loads(l); R.setdefault(r["problem"], {})[r["tag"]] = r["result"]
T = lambda r: min(r.get("time") or 60, 60) if r.get("status") == "optimal" else 60.0
base = lambda p: p[:-3] if p[-3:] in ("_q1", "_q2") else p
grp = lambda p: p[-2:] if p != base(p) else "x1"
def stat(L):
    n = len(L); m = sum(L) / n; sd = (sum((x - m) ** 2 for x in L) / max(n - 1, 1)) ** .5
    return f"{math.exp(m):.3f} [{math.exp(m-1.96*sd/n**.5):.3f}, {math.exp(m+1.96*sd/n**.5):.3f}] n={n}"
for pad in (1.0, 10.0):
    G = {}; by = {}
    for p, d in R.items():
        v = math.log((T(d["fix"]) + pad) / (T(d["old"]) + pad)); G.setdefault(grp(p), []).append(v); by.setdefault(base(p), []).append(v)
    print(f"+{pad:.0f} 秒:", "; ".join(f"{g} {stat(L)}" for g, L in sorted(G.items())), "; 3 通りの平均", stat([sum(v) / len(v) for v in by.values()]))
    if pad == 1.0: keep = by
for t in ("old", "fix"): print(t, "解けた数", {g: sum(d[t].get("status") == "optimal" for p, d in R.items() if grp(p) == g) for g in ("x1", "q1", "q2")}, "結果なし", sum(not d[t].get("status") for d in R.values()))
print("状態の変化・目的値の食い違い")
for p, d in sorted(R.items()):
    a, b = d["old"], d["fix"]
    if a.get("status") != b.get("status"): print(" ", p, a.get("status"), round(T(a), 1), a.get("objective"), "->", b.get("status"), round(T(b), 1), b.get("objective"))
    if a.get("status") == b.get("status") == "optimal" and abs(a["objective"] - b["objective"]) > 1.5e-4 * max(1, abs(a["objective"])): print("  !!", p, a["objective"], b["objective"])
print("どちらかが時間切れの最後の解 (差 % は (直し-前)/|前|、最小化なら負が良い)")
for p, d in sorted(R.items()):
    a, b = d["old"], d["fix"]
    if a.get("status") == b.get("status") == "optimal": continue
    x, y = a.get("objective"), b.get("objective")
    print(f"  {p:24s} {x} -> {y}", "" if None in (x, y) else f"{100*(y-x)/max(abs(x),1e-9):+.4f}%", f"限界 {a.get('bound')} -> {b.get('bound')}")
print("最初の解までの秒の比 (+0.1)", stat([math.log((d["fix"]["first_solution_time"] + .1) / (d["old"]["first_solution_time"] + .1)) for d in R.values() if d["fix"].get("first_solution_time") and d["old"].get("first_solution_time")]))
print("問題ごと (平均の比 1.1 以上・0.9 以下)")
for p, v in sorted(keep.items(), key=lambda t: -sum(t[1])):
    m = math.exp(sum(v) / len(v))
    if m >= 1.1 or m <= .9: print(f"  {p:20s} {m:.2f}", " ".join(f"{T(R[p+q]['old']):.1f}->{T(R[p+q]['fix']):.1f}" for q in ("", "_q1", "_q2")))
S = {}
for l in open("slicecnt.jsonl"):
    r = json.loads(l); S.setdefault(r["p"], {})[r["arm"]] = r
print("区切り (29 問の計): 回数 頼んだ計 実際の計 その間の休み | 実際/頼み")
for a in ("old", "fix"):
    C = {}
    for d in S.values():
        for k, c in d[a]["c"].items():
            t = C.setdefault(k, [0] * 4); [t.__setitem__(i, t[i] + c[i]) for i in range(4)]
    for k, c in sorted(C.items()): print(f"  {a} {k:7s} {c[0]:6d} {c[1]:9.2f} {c[2]:9.2f} {c[3]:8.2f} | {c[2]/max(c[1],1e-9):.2f}")
print("問題ごと: 前 FJ秒/LM秒 (LM の実際/頼み) -> 直し")
for p, d in sorted(S.items()):
    o = []
    for a in ("old", "fix"):
        c = d[a]["c"]; f = [sum(c.get(k, [0]*4)[i] for k in ("PRE FJ", "FJT FJ")) for i in range(4)]; m = [sum(c.get(k, [0]*4)[i] for k in ("PRE LM", "FJT LM")) for i in range(4)]
        o.append(f"FJ {f[2]:.2f} LM {m[2]:.2f} (頼み {m[1]:.2f}) 休み {f[3]+m[3]:.2f}")
    print(f"  {p:20s}", "  ->  ".join(o))
