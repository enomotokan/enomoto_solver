"""240 問の前処理の内訳の表: python3 rank.py res_p1.jsonl。rel240f (1T、600 秒) の全体の秒と並べ、前処理が 20 秒以上か全体の 1 割以上 (かつ 1 秒以上) の問題を重い順に"""
import json, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
R = [json.loads(l) for l in open(D / sys.argv[1])]
T = {}
for f in (D.parent / "rel240f_20261223").glob("res_s[0-3]*.jsonl"):
    for l in open(f):
        r = json.loads(l)
        if r["cfg"] == "def_t1": T[r["problem"]] = r["result"].get("time") or 600.0
no = [r["problem"] for r in R if r["total"] is None]
S = [r for r in R if r["total"] is not None]
H = sorted((r for r in S if r["total"] >= 20 or (r["total"] >= 1 and r["total"] >= 0.1 * T.get(r["problem"], 600))), key=lambda r: -r["total"])
def merge(st):
    o = defaultdict(float)
    for k, v in st.items():
        if not k.startswith("@"): o[k.replace("@re", "")] += v
    return o
print("前処理の表の出なかった問題 (前処理で解けた・読めない・根の前で終わった)", len(no), no)
print("対象", len(H), "問")
tot, stp = defaultdict(float), defaultdict(float); tops = defaultdict(list)
for r in H:
    o = merge(r["stages"]); top = sorted(o.items(), key=lambda t: -t[1])[:5]; rs = {k: v for k, v in r["reduce_steps"].items() if k != "total" and v < 1e6}
    for k, v in o.items(): tot[k] += v; tops[k].append((v / r["total"], r["problem"]))
    for k, v in rs.items(): stp[k] += v
    t2 = sorted(rs.items(), key=lambda t: -t[1])[:2]
    print(f"{r['problem']:32s} 前処理 {r['total']:7.1f} 全体 {T.get(r['problem'], 0):6.1f} | " + " ".join(f"{k}={v:.1f}" for k, v in top) + " | " + " ".join(f"{k}={v:.1f}" for k, v in t2))
print("\n段の秒の和 (入れ子は重なる)"); 
for k, v in sorted(tot.items(), key=lambda t: -t[1])[:22]: print(f"  {k:14s} {v:8.1f}  割合の大きい問題: " + " ".join(f"{p}:{x:.0%}" for x, p in sorted(tops[k], reverse=True)[:5]))
print("縮約の手順の和", " ".join(f"{k}={v:.1f}" for k, v in sorted(stp.items(), key=lambda t: -t[1])[:14]))
print("前処理の和", round(sum(r["total"] for r in H), 1), "/ 全問", round(sum(r["total"] for r in S), 1))
