"""全部の結果 (rahue は別) の既定と RLT の比を、RLT が根の下界の伸びに占めた割合で分けて出す: python3 ratio.py [名前...] (既定は全部)"""
import json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; S = sys.argv[1:] or "p58 heavy unused unusedB perm c9 bnatt thin p58B heavyB".split(); A = []
for s in S:
    R = {}
    for l in (D / f"{s}.jsonl").read_text().splitlines():
        r = json.loads(l); R.setdefault((r["problem"], r["th"], r["perm"]), {})[r["arm"]] = r
    for (n, th, q), d in R.items():
        if "0" not in d or "1" not in d: continue
        t = (D / f"logs_{s}/{n}__{th}T_q{q}_1.txt").read_text(); g = [float(x) for x in re.findall(r"root rlt .*?gain \S+ \(([\d.]+)%\)", t)]
        c = sum(map(int, re.findall(r"root rlt .*?chosen (\d+)", t))); A.append((th, max(g or [0]), c, math.log((d["1"]["time"] + 1) / (d["0"]["time"] + 1)), d["0"]["status"] == "time_limit", d["1"]["status"] == "time_limit"))
def show(n, v):
    if not v: return
    m = sum(x[3] for x in v) / len(v); e = (sum((x[3] - m) ** 2 for x in v) / max(1, len(v) - 1) / len(v)) ** 0.5
    print(f"{n}: {len(v)} 組 比 {math.exp(m):.3f} (対数の標準誤差 {e:.3f}) 時間切れ {sum(x[4] for x in v)} → {sum(x[5] for x in v)}")
show("全部", A); show("1T", [x for x in A if x[0] == 1]); show("4T", [x for x in A if x[0] == 4])
show("カットが 1 本も選ばれない", [x for x in A if x[2] == 0]); show("選ばれたが伸びの 5% 未満", [x for x in A if x[2] and x[1] < 5]); show("伸びの 5% 以上", [x for x in A if x[2] and x[1] >= 5])
