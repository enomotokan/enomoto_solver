"""DFPROBE の秒の比べ (`res_dfpt2.jsonl`、120 秒): 既定 (dfp2def) と DFPROBE (dfp2on) を (問題, 種, T) で組にする。
時間切れは 120 秒と数え、(秒+10) の比 (DFPROBE / 既定) の幾何平均を出す。q1 の走は両腕とも ENOMOTO_MIP_REORDER=0。
使い方: python3 dfpt2_tab.py"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for l in open(D / "res_dfpt2.jsonl"):
    r = json.loads(l); x = r["result"]; a, t = r["tag"].split("_")
    s = x["time"] if x["status"] == "optimal" else 120.0
    R[(r["problem"], r["seed"], t, a)] = (s, x["status"], x.get("bound"), x.get("nodes"))
print("| T | 問題 | 種 | 既定 | DFPROBE | 比 |"); print("|---|---|---|---|---|---|")
lg = {}
for (p, sd, t, a) in sorted(R):
    if a != "dfp2def" or (p, sd, t, "dfp2on") not in R:
        continue
    d0, d1 = R[(p, sd, t, a)], R[(p, sd, t, "dfp2on")]
    f = lambda v: f"{v[0]:.1f} 秒" if v[1] == "optimal" else f"時間切れ (下界 {v[2]:.6g})"
    q = (d1[0] + 10) / (d0[0] + 10)
    lg.setdefault((t, p.split("__")[0]), []).append(math.log(q)); lg.setdefault((t, "*"), []).append(math.log(q)); lg.setdefault(("*", "*"), []).append(math.log(q))
    print(f"| {t} | {p} | {sd} | {f(d0)} | {f(d1)} | {q:.3f} |")
print("\n| T | 問題 | 組 | (秒+10) の比の幾何平均 |"); print("|---|---|---|---|")
for k in sorted(lg):
    print(f"| {k[0]} | {k[1]} | {len(lg[k])} | {math.exp(sum(lg[k]) / len(lg[k])):.3f} |")
