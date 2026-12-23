"""WS + RSTPREV=nr の 4T の確かめのまとめ: python3 pvsumm.py (res_pv_t4_{a,b}.jsonl、版 ef038a1a0f、P58 4T で判定の変わった 9 問 × 種 1〜3 × def・WS・WSnr)。
問題ごとに 3 種の (秒+10) の幾何平均の比と、RSTPREV が通さなかった (block が真の) 回数を出す"""
import gzip, json, math, collections
from pathlib import Path
D = Path(__file__).resolve().parent
R = collections.defaultdict(dict)
for f in ("res_pv_t4_a.jsonl", "res_pv_t4_b.jsonl"):
    for r in map(json.loads, open(D / f)):
        x = r["result"]; R[(r["problem"], r["seed"])][r["tag"].split("_")[1]] = x["time"] if x["status"] == "optimal" else r["tl"]
def blocks(p, s):
    n = 0
    for l in gzip.open(D / "logs" / f"pv_WSnr_t4_{p}_s{s}_ours.log.gz", "rt", errors="replace"):
        if l.startswith("MIP: RSTPREV") and "(rule" in l:
            n += l.split("-> block")[1].split("(rule")[0].count("true") > 0 and ("rule n and" in l)
    return n
lg = lambda a, b: math.log((a + 10) / (b + 10))
P = collections.defaultdict(lambda: collections.defaultdict(list)); A = collections.defaultdict(list)
for (p, s), v in sorted(R.items()):
    for k, (a, b) in {"WS/def": ("WS", "def"), "WSnr/def": ("WSnr", "def"), "WSnr/WS": ("WSnr", "WS")}.items():
        P[p][k].append(lg(v[a], v[b])); A[k].append(lg(v[a], v[b]))
    print(f"{p:20s} s{s}  def {v['def']:6.1f}  WS {v['WS']:6.1f}  WSnr {v['WSnr']:6.1f}  RSTPREV の行 {sum(1 for l in gzip.open(D / 'logs' / f'pv_WSnr_t4_{p}_s{s}_ours.log.gz', 'rt', errors='replace') if l.startswith('MIP: RSTPREV'))}")
g = lambda L: math.exp(sum(L) / len(L))
for p, d in P.items():
    print(f"{p:20s} " + "  ".join(f"{k} {g(L):.2f}" for k, L in d.items()))
print("全 27 組  " + "  ".join(f"{k} {g(L):.3f}" for k, L in A.items()))
