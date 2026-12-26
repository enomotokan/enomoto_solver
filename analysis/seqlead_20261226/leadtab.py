"""lead.jsonl の表 (既定と G5SEQ_LEAD=1 の根の LP): python leadtab.py。秒は LCG の壁時計も入った根の LP の秒、時間切れは始まりから 300 秒まで"""
import json, math, os, re
W = os.path.dirname(os.path.abspath(__file__)); D = {}
for r in map(json.loads, open(f"{W}/lead.jsonl")): D.setdefault((r["p"], r["seed"]), {})[r["arm"]] = r
t = lambda r: r.get("lp_s", 300 - float(r.get("start", 0)))
def won(r):
    x = " ".join(r["race"]); return "写し" if "copy won" in x else "なし" if re.search(r"unscaled Optimal", x) else "競わず" if "unscaled" not in x else "×"
g = lambda r: ("" if "lp_s" in r else ">") + f"{t(r):.1f} ({r.get('iters')}, {won(r)})"
P = {}; n = [0, 0]; print("| 問題 | 種 | 既定: 秒 (反復, 勝ち) | LEAD=1 | 比 |\n|---|---|---|---|---|")
for (p, s), d in D.items():
    if len(d) < 2: continue
    a, b = d["def"], d["lead"]; x = (t(b) + 1) / (t(a) + 1); n[0] += "lp_s" in a; n[1] += "lp_s" in b
    print(f"| {p} | {s} | {g(a)} | {g(b)} | {x:.2f} |"); P.setdefault(p, []).append(math.log(x))
l = [sum(v) / len(v) for v in P.values()]; m = sum(l) / len(l); s = math.sqrt(sum((x - m) ** 2 for x in l) / (len(l) - 1) / len(l))
print(f"\n問題ごとに平均した (秒+1) の比 {math.exp(m):.3f} [{math.exp(m - 2.12 * s):.3f}, {math.exp(m + 2.12 * s):.3f}] {len(l)} 問、終わった数 {n[0]} → {n[1]}")
