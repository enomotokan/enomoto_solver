"""未使用の問題の集計: RLT のカットが根で 1 本でも選ばれたか (SEPLEARN の chosen の合計) で分けて、並べ替えごとの比を出す。python3 agg2.py 結果.jsonl"""
import json, math, re, sys
from pathlib import Path
f = Path(sys.argv[1]); R = {}
for l in f.read_text().splitlines():
    r = json.loads(l); R.setdefault((r["problem"], r["th"], r["perm"]), {})[r["arm"]] = r
G = {}; T = {}
for (n, th, q), d in sorted(R.items()):
    if len(d) < 2: continue
    a, b = d["0"], d["1"]; L = (Path("logs_" + f.stem) / f"{n}__{th}T_q{q}_1.txt").read_text()
    c = sum(int(m) for m in re.findall(r"root rlt .*?chosen (\d+)", L)); rs = len(re.findall(r"root rlt ", L))
    x = math.log((b["time"] + 1) / (a["time"] + 1)); k = (th, "カットあり" if c else "カットなし"); G.setdefault(k, []).append(x); G.setdefault((th, f"並び {q}"), []).append(x)
    T.setdefault(n, []).append(f"q{q} {a['time']:.0f}{'*' if a['status']=='time_limit' else ''}/{b['time']:.0f}{'*' if b['status']=='time_limit' else ''} 本数{c}({rs})")
for n, v in T.items():
    if len(v) > 1: print(f"{n:28s}", " | ".join(v))
for k, v in sorted(G.items()):
    m = sum(v) / len(v); s = (sum((x - m) ** 2 for x in v) / max(1, len(v) - 1)) ** .5
    print(k, len(v), f"比 {math.exp(m):.3f}  (±1 標準誤差 {math.exp(m - s / len(v) ** .5):.3f}〜{math.exp(m + s / len(v) ** .5):.3f})")
