"""腕ごとの手間 (終わりの `MIP: TICKS cpu … total N`、1T) の比。python3 arm_s6.py <基準の札> res.jsonl… : 腕ごとに幾何平均 (解けた問題だけ。+10 は手間の秒に 10 を足した比) と問題ごとの比 (= は道筋が同じ、数字だけは違う、TL は時間切れ)"""
import gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
R = [json.loads(l) for f in sys.argv[2:] for l in open(f)]
def tk(r):
    t = gzip.open(D / "logs" / f"{r['tag']}_{r['problem']}_s{r['seed']}.log.gz", "rt").read()
    m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", t, re.M); return int(m[-1]) if m else None
B = {(r["problem"], r["seed"]): (r, tk(r)) for r in R if r["tag"] == sys.argv[1]}
for a in dict.fromkeys(r["tag"] for r in R if r["tag"] != sys.argv[1]):
    L, S, out = [], [], []
    for r in R:
        k = (r["problem"], r["seed"])
        if r["tag"] != a or k not in B: continue
        b, tb = B[k]; t = tk(r); ok = r["result"]["status"] == "optimal"; bok = b["result"]["status"] == "optimal"
        if ok and bok and t and tb:
            q = t / tb; L.append(math.log(q)); S.append(math.log((t / 1e9 + 10) / (tb / 1e9 + 10))); out.append(f"{k[0]} {'=' if t == tb else format(q, '.2f')}")
        else: out.append(f"{k[0]} {'TL' if not ok else 'ok'}/{'TL' if not bok else 'ok'}")
    print(f"{a:8s} {math.exp(sum(L) / len(L)) if L else float('nan'):.3f} ({len(L)} 本、+10 を足すと {math.exp(sum(S) / len(S)) if S else float('nan'):.3f})  " + "  ".join(out))
