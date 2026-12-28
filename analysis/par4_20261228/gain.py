"""4 節の見込み (上限): python gain.py → out/gain.txt。4T の 94 問 (12 問は 3 種の平均、82 問は種 1) について、部品が次の形になったときの時間の比。
列挙は 4 本で 1/3 の秒に (並びの損を 1 本ぶん見る)、従の準備は 0 になって木の秒が 3/4 × 準備だけ縮む、ほかは主の待ち・占有の秒がまるごと消えるとした。道筋は変わらないとした粗い上限。"""
import gzip, json, math, re, sys
from collections import defaultdict
import phases
from phases import D
from parts import one
import parts
rows = defaultdict(list)
for f in ("res", "survey"):
    R = {}
    for l in open(D / f"out/{f}.jsonl"):
        r = json.loads(l)
        if r["th"] == "4": R[(r["p"], "4", r["seed"])] = r
    phases.R.clear(); phases.R.update(R)
    for k, r in R.items():
        o = one(k); L = gzip.open(D / f"out/logs/{k[0]}_t4_s{k[2]}.log.gz", "rt", errors="replace").read()
        rd = max([float(x) for x in re.findall(r"tid [1-9] ready ([0-9.]+)s", L)] or [0])
        t = r["result"]["time"]
        v = {"①列挙": o["enum"] * 2 / 3, "②従の準備": rd * .75, "③裏のカット待ち": o["bg"], "④内点の丸め": o["int"], "⑤並列 sub-MIP 待ち": o["sub"], "⑥根の強分枝": o["sb"]}
        rows[k[0]].append((t, r["result"]["status"], v, {"①列挙": o["enum"], "②従の準備": rd, "③裏のカット待ち": o["bg"], "④内点の丸め": o["int"], "⑤並列 sub-MIP 待ち": o["sub"], "⑥根の強分枝": o["sb"]}))
print(f"{len(rows)} 問\n| 部品 | 94 問の幾何平均の上限 | 1 秒以上かつ 5% 以上の問題 | 問題 (秒 → 上限、部品の秒) |\n|---|---|---|---|")
for n in ["①列挙", "②従の準備", "③裏のカット待ち", "④内点の丸め", "⑤並列 sub-MIP 待ち", "⑥根の強分枝"]:
    z = []; s = 0
    for p, a in rows.items():
        t = sum(x[0] for x in a) / len(a); g = sum(x[2][n] for x in a) / len(a); q = sum(x[3][n] for x in a) / len(a)
        tl = any(x[1] == "time_limit" for x in a)
        if not tl: s += math.log(max(t - g, .05 * t) / t)
        if q >= 1 and g >= .05 * t: z.append((g / t, p, t, g, q, tl))
    z.sort(reverse=True)
    print(f"| {n} | {math.exp(s / len(rows)):.3f} | {len(z)} | " + "、".join(f"{p[:20]} {t:.0f}→{t - g:.0f} ({q:.1f}){'*' if tl else ''}" for _, p, t, g, q, tl in z) + " |")
print("(* は時間切れの回があり、幾何平均に入れていない)")
print("従の準備が 2 秒以上:", "、".join(f"{p[:20]} {max(x[3]['②従の準備'] for x in a):.0f}" for p, a in sorted(rows.items(), key=lambda q: -max(x[3]["②従の準備"] for x in q[1])) if max(x[3]["②従の準備"] for x in a) >= 2))
