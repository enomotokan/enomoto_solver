"""働く問題の比べの集計。python3 sum_fire.py res_fire.jsonl [...]
1T・4T ごとに 秒・ノード・解・下界の表 (Markdown) と、秒+10 の相乗平均の比 (ra/def)。4T は判定のログも見る。"""
import json, sys, gzip, math, os
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); a, t = r["tag"].rsplit("_t", 1); R.setdefault(int(t), {}).setdefault((r["problem"], r["seed"]), {})[a] = r["result"]
def cell(x):
    if x["status"] == "optimal": return f"{x['time']:.1f}"
    o, b = x.get("objective"), x.get("bound")
    return f"時間切れ (解 {o:.6g}・下界 {b:.6g})" if o is not None and b is not None else f"{x['status']} (解 {o}・下界 {b})"
def ran(a, t, p, s):
    f = f"logs/{a}_t{t}_{p}_s{s}{'' if t == 1 else '_t%d' % t}_ours.log.gz"
    if not os.path.exists(f): return "?"
    z = gzip.open(f, "rt", errors="replace").read()
    if "run the sub-MIP heuristics first" not in z: return "回さず"
    return "良くした" if "restart improved" in z else "良くせず" if "did not improve" in z else "途中"
for t in sorted(R):
    print(f"\n### {t}T\n\n| 問題 | 種 | 既定 (秒) | `ra` (秒) | ノード 既定 → `ra` | `ra` の先回し |\n|---|---|---|---|---|---|")
    L = []; by = {}; solved = [0, 0]; bad = []
    for (p, s), v in sorted(R[t].items()):
        if len(v) < 2: continue
        d, r = v["def"], v["ra"]; g = math.log((r["time"] + 10) / (d["time"] + 10)); L.append(g); by.setdefault(p, []).append(g)
        solved[0] += d["status"] == "optimal"; solved[1] += r["status"] == "optimal"
        if d["status"] == r["status"] == "optimal" and abs(d["objective"] - r["objective"]) > 1e-4 * max(1, abs(d["objective"])): bad.append((p, s))
        print(f"| {p} | {s} | {cell(d)} | {cell(r)} | {d['nodes']} → {r['nodes']} | {ran('ra', t, p, s)} |")
    if L:
        m = sum(L) / len(L); sd = (sum((x - m) ** 2 for x in L) / max(1, len(L) - 1)) ** .5 / len(L) ** .5
        print(f"\n{len(L)} 組: 秒+10 の比 {math.exp(m):.3f} (±1 標準誤差 {math.exp(m-sd):.3f}〜{math.exp(m+sd):.3f})、解けた数 {solved[0]} → {solved[1]}、答えの食い違い {bad or 'なし'}")
        print("問題ごと: " + "、".join(f"{p} {math.exp(sum(x)/len(x)):.3f}" for p, x in by.items()))
