"""res.jsonl を README の表 (Markdown) にする: python3 table.py。
勝 = 終わりの解の良い側 (相対 1e-4 を超える差だけ。どちらも解き切った問題は時間を比べ、5% を超える差だけ)。=0 の側の「直した回」は wins、秒は根 + 別スレッドの合計。"""
import json
from pathlib import Path
R = {}
for l in open(Path(__file__).with_name("res.jsonl")):
    r = json.loads(l); R[r["problem"], r["seed"], r["arm"]] = r
OPT = {l.split()[1]: float(l.split()[2]) for l in open(Path(__file__).parents[2] / "scripts/miplib2017-v31.solu") if l.startswith("=opt=")}
g = lambda x: "-" if x is None else f"{round(x, 6):.7g}"
print("| 問題 | 最適 | 種 | 終わりの解 os / 0 | 下界 os / 0 | 最初の解 (秒) os / 0 | 全体の秒 os / 0 | 0 の側の解探しが直した回 | その秒 | 良い側 |\n|---|--:|--:|--:|--:|--:|--:|---|--:|---|")
n = {}
for p in dict.fromkeys(k[0] for k in R):
    for s in "12":
        a, b = R.get((p, s, "os")), R.get((p, s, "0"))
        if not a or not b: continue
        x, y = a["objective"], b["objective"]; both = a["status"] == b["status"] == "optimal"
        if both: w = "同じ" if abs(a["time"] - b["time"]) <= .05 * max(a["time"], b["time"]) else ("os (秒)" if a["time"] < b["time"] else "0 (秒)")
        elif x is None or y is None: w = "同じ" if x == y else ("0" if x is None else "os")
        elif abs(x - y) <= 1e-4 * max(1, abs(x), abs(y)): w = "同じ" if a["status"] == b["status"] else ("os (証明)" if a["status"] == "optimal" else "0 (証明)")
        else: w = "os" if x < y else "0"
        n.setdefault(w, []).append(f"{p}:{s}")
        win = "、".join(f"{v[3]} {v[0]:.0f} 秒 {g(v[1])}→{g(v[2])}" for v in b["wins"]) or "なし"
        print(f"| {p} | {g(OPT.get(p))} | {s} | {g(x)} / {g(y)} | {g(a['bound'])} / {g(b['bound'])} | {a['first'] or 0:.1f} / {b['first'] or 0:.1f} | {a['time']:.0f} / {b['time']:.0f} | {win} | {sum(b['hs'].values()) + sum(b['par'].values()):.1f} | {w} |")
print()
for k, v in n.items(): print(f"- {k}: {len(v)} ({' '.join(v)})")
