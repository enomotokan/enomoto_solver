"""DFPROBE の秒の比べ 3 (`res_dfpt3.jsonl`、120 秒、5.12): 既定 (dfp3def)・DFPROBE (dfp3on)・上限をゆるめた腕 (dfp3wide) を
(問題, 種, T) で組にする。時間切れは 120 秒と数え、(秒+10) の比 (腕 / 既定) の幾何平均を出す。q1 の走は 3 腕とも ENOMOTO_MIP_REORDER=0。
時間切れどうしは下界と暫定解の値も並べる。
使い方: python3 dfpt3_tab.py"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for l in open(D / "res_dfpt3.jsonl"):
    r = json.loads(l); x = r["result"]; a, t = r["tag"].split("_")
    s = x["time"] if x["status"] == "optimal" else 120.0
    R[(r["problem"], r["seed"], t, a)] = (s, x["status"], x.get("bound"), x.get("objective"))
def f(v):
    if v is None:
        return "-"
    if v[1] == "optimal":
        return f"{v[0]:.1f} 秒"
    b = "なし" if v[2] is None or not math.isfinite(v[2]) else f"{v[2]:.6g}"
    o = "なし" if v[3] is None else f"{v[3]:.6g}"
    return f"切れ (下界 {b}、解 {o})"
print("| T | 問題 | 既定 | DFPROBE | 比 | ゆるめた腕 | 比 |"); print("|---|---|---|---|---|---|---|")
lg = {}
for (p, sd, t, a) in sorted(R):
    if a != "dfp3def":
        continue
    d0 = R[(p, sd, t, a)]; row = [f(d0)]
    for arm in ("dfp3on", "dfp3wide"):
        d1 = R.get((p, sd, t, arm))
        if d1 is None:
            row += ["-", "-"]; continue
        q = (d1[0] + 10) / (d0[0] + 10)
        for k in ((arm, t, p.split("__")[0]), (arm, t, "*"), (arm, "*", "*")):
            lg.setdefault(k, []).append(math.log(q))
        row += [f(d1), f"{q:.3f}"]
    print(f"| {t} | {p} | " + " | ".join(row) + " |")
print("\n| 腕 | T | 問題 | 組 | (秒+10) の比の幾何平均 |"); print("|---|---|---|---|---|")
for k in sorted(lg):
    print(f"| {k[0]} | {k[1]} | {k[2]} | {len(lg[k])} | {math.exp(sum(lg[k]) / len(lg[k])):.3f} |")
