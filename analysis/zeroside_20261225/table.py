"""res.jsonl (版 2) の表: python3 table.py [スレッド] [種]。問題ごとに def / z の最初の解の秒・終わりの値・下界・終わり方・秒と、目的 0 の解を受け取った秒。"""
import json, sys
from pathlib import Path
R = {(r["th"], r["seed"], r["problem"], r["arm"]): r for r in map(json.loads, open(Path(__file__).with_name("res.jsonl")))}
T = {int(sys.argv[1])} if len(sys.argv) > 1 else {1, 4}; S = {sys.argv[2]} if len(sys.argv) > 2 else {"1", "2"}
def g(x): return "—" if x is None else f"{x:.7g}"
print("| T | 種 | 問題 | 最初の解 (秒) 切 / 入り | 値 切 / 入り | 下界 切 / 入り | 終わり 切 / 入り | 目的 0 の解 |\n|" + "---|" * 8)
for (th, s, p, a), d in sorted(R.items(), key=lambda k: (k[0][0], k[0][1], k[0][2])):
    z = R.get((th, s, p, "z"))
    if a != "def" or z is None or th not in T or s not in S: continue
    f = lambda k: f"{g(d.get(k))} / {g(z.get(k))}"
    e = " / ".join(f"{r['status']} {r.get('time', 0):.0f}s" for r in (d, z)).replace("time_limit", "TL").replace("optimal", "opt")
    q = [f"{i[0]:.0f}s {g(i[1])}" for i in z["incs"] if i[2] == "zero objective"]
    same = "、同じ道" if d["sig"] == z["sig"] and d["nodes"] == z["nodes"] else ""
    print(f"| {th} | {s} | {p} | {f('first')} | {f('objective')} | {f('bound')} | {e} | {', '.join(q) or ('子なし' if not z['side'] else '—')}{same} |")
