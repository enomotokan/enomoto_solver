"""60 秒の 2 腕 (1T) の洗い出し: 道筋の変わった問題を出す。python3 screen.py res_t1_60.jsonl 。
両方解けた組は状態・ノード数・目的値が同じなら「同じ」。時間切れの組は、木の進みの行のうちノード数が 2 腕に共通するものを探し、
LP の反復数が全部一致すれば「同じ」、食い違えば「変わる」、共通の行が 1000 ノードより前にしかなければ「不明」(300 秒で回す側に入れる)。木に入らない (ノード 0・1) 組は「木なし」。"""
import gzip, json, re, sys
from pathlib import Path
L = Path(__file__).resolve().parent / "logs"; R = {}
for l in open(sys.argv[1]): r = json.loads(l); R.setdefault(r["problem"], {})[r["tag"][:3]] = r
def pts(r):
    t = gzip.open(L / f"{r['tag']}_{r['problem']}_s{r['seed']}_ours.log.gz", "rt").read()
    w = re.findall(r"mean dual degeneracy ([\d.]+), weight ([\d.e+-]+)", t)
    return {int(a): int(b) for a, b in re.findall(r"nodes +(\d+) open +\d+ lb \S+ ub \S+ lp_iters (\d+)", t)}, w[-1] if w else None
C = {}
for p, d in R.items():
    a, b = d["def"], d["not"]; x, y = a["result"], b["result"]; pa, wa = pts(a); pb, wb = pts(b)
    if x["status"] == y["status"] != "time_limit" and x["nodes"] == y["nodes"] and x["objective"] == y["objective"]: c = "木なし" if x["nodes"] <= 1 else "同じ"
    elif max(x["nodes"] or 0, y["nodes"] or 0) <= 1: c = "木なし"
    elif "time_limit" in (x["status"], y["status"]) and x["status"] == y["status"]:
        k = [n for n in pa if n in pb]; c = "変わる" if any(pa[n] != pb[n] for n in k) else "同じ" if max(k, default=0) >= 1000 else "不明"
    else: c = "変わる"
    C.setdefault(c, []).append(p)
    print(f"{c}\t{p}\t{x['status']}/{y['status']}\tノード {x['nodes']}/{y['nodes']}\t秒 {x['time']:.1f}/{y['time']:.1f}\t退化・重み {wa}/{wb}")
for c, v in C.items(): print(f"\n{c} {len(v)}: {' '.join(v)}")
