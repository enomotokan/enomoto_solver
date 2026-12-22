"""PLUNGEDEEP 本計測 (res_<台>.jsonl) を問題ごとにまとめる (README.md の 4 節)。

使い方: python3 summarize.py [res_*.jsonl ...]  (省略時は res_Eug・res_Gzxc・res_FMc3・res_Ewwj・res_GGo5 のうちあるもの)
- 表 1: 解けた (optimal) 回の時間と、時間切れの回の (目的値, 下界) を分けて並べる。
- 表 2: 選べる場面での兄弟の割合 (t・r)、終わり方の割合、開いたノードの最大、最初の解・最後の改善の時刻。
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

D = Path(__file__).resolve().parent
files = [Path(a) for a in sys.argv[1:]] or [D / f"res_{k}.jsonl" for k in ("Eug", "Gzxc", "FMc3", "Ewwj", "GGo5")]
rows = []
for f in files:
    if f.exists():
        rows += [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
ARMS = ["def", "l", "t", "r"]
by = defaultdict(dict)
for r in rows:
    by[(r["problem"], r["seed"])][r["arm"]] = r


def fmt_g(x):
    return "-" if x is None else f"{x:.6g}"


print("## 表 1: 解けた時間 (秒) と、時間切れの回の 目的値 / 下界\n")
print("| 問題 | 種 | " + " | ".join(ARMS) + " |")
print("|---|---|" + "---|" * len(ARMS))
solved = defaultdict(int)
tsum = defaultdict(list)
for (p, s) in sorted(by):
    cells = []
    for a in ARMS:
        r = by[(p, s)].get(a)
        if r is None:
            cells.append("")
            continue
        res = r["result"]
        if res["status"] == "optimal":
            solved[a] += 1
            cells.append(f"**{res['time']:.0f}**")
        else:
            cells.append(f"{fmt_g(res.get('objective'))} / {fmt_g(res.get('bound'))}")
        tsum[a].append((p, s, res["time"] if res["status"] == "optimal" else 600.0))
    print(f"| {p} | {s} | " + " | ".join(cells) + " |")
n = len(by)
print(f"\n解けた数 ({n} 組中): " + "、".join(f"{a} {solved[a]}" for a in ARMS))
# 4 腕そろった組で、時間 (時間切れは 600) の def 比の幾何平均 (shift 1)
full = [k for k in by if all(a in by[k] for a in ARMS)]
for a in ARMS[1:]:
    lg = []
    for k in full:
        t = {b: (by[k][b]["result"]["time"] if by[k][b]["result"]["status"] == "optimal" else 600.0) for b in ("def", a)}
        lg.append(math.log((t[a] + 1) / (t["def"] + 1)))
    print(f"- {a}: 時間の def 比の幾何平均 (shift 1、{len(lg)} 組) {math.exp(sum(lg) / len(lg)):.3f}" if lg else "")

print("\n## 表 2: 選びの割合・終わり方・開いたノード・解の時刻\n")
print("| 問題 | 種 | 腕 | 潜り | 兄弟を選んだ割合 (選べた回) | 実行不能の葉 | 刈り込み | ノード上限 | 開いた最大 | 最初の解 (秒) | 最後の改善 (秒) |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for (p, s) in sorted(by):
    for a in ARMS:
        r = by[(p, s)].get(a)
        if r is None:
            continue
        pd = r.get("pd") or {}
        dv = pd.get("dives", 0)
        ch = pd.get("ch_sib", 0) + pd.get("ch_queue", 0)
        rat = f"{pd['ch_sib'] / ch:.3f} ({ch})" if ch else "-"
        pc = (lambda k: f"{pd.get(k, 0) / dv:.2f}" if dv else "-")
        fs, li = ((v[0] if isinstance(v, list) else v) for v in (r.get("first_sol"), r.get("last_imp")))
        print(f"| {p} | {s} | {a} | {dv} | {rat} | {pc('leaf_inf')} | {pc('pruned')} | {pc('cut_nodes')} | {pd.get('open_max', '-')} | {fmt_g(fs)} | {fmt_g(li)} |")
