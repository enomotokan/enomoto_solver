"""holdcnt_4t.jsonl の集計: python3 holdtab.py"""
import json, math
R = {}
for l in open("holdcnt_4t.jsonl"):
    r = json.loads(l); R.setdefault(r["p"], {})[r["arm"]] = r
R = {p: d for p, d in R.items() if len(d) == 2}
print("組", len(R))
for a in "0m":
    C = {}; mx = []
    for p, d in R.items():
        for k, v in d[a]["c"].items():
            c = C.setdefault(k, [0, 0, 0, 0, 0]); c[4] += 1
            for i in range(4): c[i] += v[i]
        mx.append((d[a]["past_max_us"], p))
    print(f"腕 {a}: 場所+時計 (w 壁, t 手間, f 全部; 末尾 p = 期限切れで呼ばれた)")
    for k, v in sorted(C.items(), key=lambda t: -t[1][0]): print(f"   {k:10s} 呼 {v[0]:7d} 点を改善 {v[1]:5d} 最良を更新 {v[2]:5d} 計 {v[3]/1e6:8.3f} 秒 平均 {v[3]/v[0]:9.1f} us 問題 {v[4]}")
    print("   期限切れの 1 回の最大 (us)", sorted(mx, reverse=True)[:6], "休みが 0 でない問題", sum(d[a]["held_ms"] > 0 for d in R.values()))
    n = sum(v[0] for k, v in C.items()); q = sum(v[0] for k, v in C.items() if k.endswith("p")); print(f"   期限切れ {q} / {n}")
T = lambda r: min(r["time"] or 30, 30) if r["status"] == "optimal" else 30
L = [math.log((T(d["m"]) + 1) / (T(d["0"]) + 1)) for d in R.values()]; m = sum(L) / len(L); s = (sum((x - m) ** 2 for x in L) / (len(L) - 1) / len(L)) ** .5
print(f"秒の比 m/0 (+1) {math.exp(m):.3f} [{math.exp(m-1.96*s):.3f}, {math.exp(m+1.96*s):.3f}]")
b = w = 0
for p, d in sorted(R.items()):
    x, y = d["0"], d["m"]
    if x["status"] != y["status"]: print("  状態", p, x["status"], T(x), y["status"], T(y))
    if x["obj"] is not None and y["obj"] is not None:
        e = (y["obj"] - x["obj"]) / max(1, abs(x["obj"]))
        if abs(e) > 1e-4: print(f"  解 {p} {x['obj']:.6g} -> {y['obj']:.6g} ({x['status']}/{y['status']})")
    elif x["obj"] != y["obj"]: print("  解の有無", p, x["obj"], y["obj"])
