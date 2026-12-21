"""P58 600 秒・種 1 の bc と abc の比べ (res_p58bc_s0〜3.jsonl、分担 0・1 = 1T、2・3 = 4T) を集計する: python3 sum_p58bc.py > sum_p58bc.txt
解けた数、(秒+10) の幾何平均 - 10 (未解決は 600)、比 abc/bc、1.5 倍を超えて違う問題、両方解けた問題の目的値の食い違い"""
import json, math
from pathlib import Path
D = Path(__file__).resolve().parent
def t(x): return x["time"] if x["status"] == "optimal" else 600.0
for th, sh in (("1T", [0, 1]), ("4T", [2, 3])):
    d = {}
    for k in sh:
        for l in open(D / f"res_p58bc_s{k}.jsonl"):
            r = json.loads(l); d.setdefault(r["problem"], {})[r["cfg"][:-3]] = r["result"]
    ps = sorted(d)
    sol = {a: sum(d[p][a]["status"] == "optimal" for p in ps) for a in ("abc", "bc")}
    g = {a: math.exp(sum(math.log(t(d[p][a]) + 10) for p in ps) / len(ps)) - 10 for a in ("abc", "bc")}
    ratio = math.exp(sum(math.log((t(d[p]["abc"]) + 10) / (t(d[p]["bc"]) + 10)) for p in ps) / len(ps))
    print(f"== {th}: {len(ps)} 問、解けた数 abc {sol['abc']}・bc {sol['bc']}、幾何平均 (秒+10) - 10: abc {g['abc']:.1f}・bc {g['bc']:.1f}、比 abc/bc {ratio:.3f}")
    for p in ps:
        a, b = t(d[p]["abc"]) + 10, t(d[p]["bc"]) + 10
        if max(a, b) > 1.5 * min(a, b):
            print(f"  {p}: abc {d[p]['abc']['status']} {t(d[p]['abc']):.1f}、bc {d[p]['bc']['status']} {t(d[p]['bc']):.1f}")
    mis = [p for p in ps if d[p]["abc"]["status"] == d[p]["bc"]["status"] == "optimal" and abs(d[p]["abc"]["objective"] - d[p]["bc"]["objective"]) > 1e-6 * max(1.0, abs(d[p]["abc"]["objective"]))]
    print(f"  目的値の食い違い: {mis or 'なし'}")
