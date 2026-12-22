"""CUTNOCAP r の P58 1T (種 1) の def と r を並べる: python3 p58ncsumm.py res_p58nc_FMc3.jsonl res_p58nc_FKBv.jsonl
各問題: 状態・秒・ノード・最終の上下界・根の下界、ログの最初の CUTSTOP の行から止まった理由・ラウンド数・根のループの終わりの秒 (t)。
def と r でラウンド数が同じ問題は、道筋が一致するはずなのでノード数の一致も見る。"""
import gzip, json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for f in sys.argv[1:]:
    for l in open(D / f):
        r = json.loads(l); R.setdefault(r["problem"], {})[r["tag"].split("_")[1]] = r
def cs(p, a):
    for l in gzip.open(D / "logs" / f"p58nc_{a}_{p}_s1_ours.log.gz", "rt", errors="replace"):
        if l.startswith("CUTSTOP"):
            return json.loads(l.split(" ", 1)[1])
    return {}
g = []; same = []; samediff = []; nsolved = {"def": 0, "r": 0}
print("| 問題 | def 状態 秒 ノード | r 状態 秒 ノード | 根の下界 def → r | 止まり方 def / r (ラウンド) | 根のループの終わり def / r (秒) |")
print("|---|---|---|---|---|---|")
for p in sorted(R):
    d, r = R[p]["def"], R[p]["r"]; cd, cr = cs(p, "def"), cs(p, "r")
    for a, x in (("def", d), ("r", r)): nsolved[a] += x["result"]["status"] == "optimal"
    td, tr = d["result"]["time"], r["result"]["time"]
    g.append(math.log((tr + 10) / (td + 10)))
    if cd.get("rounds") is not None and cd.get("rounds") == cr.get("rounds"):
        (same if d["result"]["nodes"] == r["result"]["nodes"] else samediff).append(p)
    f = lambda x: f"{x['result']['status'][:3]} {x['result']['time']:.1f} {x['result']['nodes']}"
    rb = lambda x: f"{x['result'].get('root_bound'):.6g}" if x["result"].get("root_bound") is not None else "-"
    print(f"| {p} | {f(d)} | {f(r)} | {rb(d)} → {rb(r)} | {cd.get('reason','-')} {cd.get('rounds','-')} / {cr.get('reason','-')} {cr.get('rounds','-')} | {cd.get('t',float('nan')):.1f} / {cr.get('t',float('nan')):.1f} |")
print(f"\n問題 {len(R)}、解けた数 def {nsolved['def']} / r {nsolved['r']}、(秒+10) の幾何平均 r/def {math.exp(sum(g)/len(g)):.3f}")
print(f"ラウンド数が同じ {len(same)+len(samediff)} 問のうち、ノード数も同じ {len(same)}、違う {len(samediff)}: {samediff}")
