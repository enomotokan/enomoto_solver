"""res.jsonl の集計: python3 table.py 腕 [開始の日時 "12-29 20:00"]  → (問題, スレッド, 並び, 種) ごとの既定と腕の秒、比の幾何平均 (時間切れは上限の秒)"""
import json, math, sys
from pathlib import Path
A = sys.argv[1]; S = sys.argv[2] if len(sys.argv) > 2 else ""; G = {}
for r in map(json.loads, open(Path(__file__).parent / "res.jsonl")):
    if r["at"] >= S: G.setdefault((r["p"], r["th"]), {}).setdefault((r["q"], r["seed"], r["tl"]), {})[r["arm"]] = r
f = lambda r: f"{r['time']:.1f}{'' if r['status'] in ('optimal', 'infeasible') else '*'}"
for k, v in sorted(G.items()):
    L = [(q, x["off"], x[A]) for q, x in sorted(v.items()) if "off" in x and A in x]
    if not L: continue
    R = [math.log(b["time"] / a["time"]) for _, a, b in L]
    print(k[0], f"{k[1]}T", "比 %.3f" % math.exp(sum(R) / len(R)), "  ".join(f"q{q[0]}s{q[1]} {f(a)}→{f(b)}(切{b['left']}続{b['resumed']})" for q, a, b in L))
