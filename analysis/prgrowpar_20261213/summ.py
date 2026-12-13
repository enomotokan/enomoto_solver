"""run.py の結果を集計する: python analysis/prgrowpar_20261213/summ.py [ファイル ...] (既定は res_s*.jsonl)
集合 (p58・proof) ごとに、腕の対 (A / B) を比べる: holdpg/hold・parpg/par (PRGROW の効き)、par/hold (PARLCG の効き)、
hold/def・parpg/def (既定との差)。両方がある問題で:
- 解けた数 (optimal・infeasible)、crash・killed の数、秒のずらした幾何平均 (ずらし 1 秒、時間切れは上限の秒) と比 A/B
- 1.3 倍を超えて違った問題 (どちらかが 1 秒以上)、状態が違う問題"""
import json, sys, glob, math, collections
from pathlib import Path
D = Path(__file__).resolve().parent
FS = sys.argv[1:] or sorted(glob.glob(str(D / "res_s*.jsonl")))
R = {}
for F in FS:
    for l in open(F):
        if l.strip():
            r = json.loads(l)
            k = (r["problem"], r["set"], r["cfg"], r["seed"])
            if r["result"].get("status") in ("crash", "fetch_error"):
                R.setdefault(k, r)
            else:
                R[k] = r
print("行", len(R), "版", sorted({r.get("commit") for r in R.values()}), "機械", collections.Counter(r.get("cpu") for r in R.values()))
SOLVED = ("optimal", "infeasible")
def secs(r):
    res = r["result"]
    return res.get("time", r["tl"]) if res.get("status") in SOLVED else r["tl"]
def sgm(v, s=1.0):
    return math.exp(sum(math.log(x + s) for x in v) / len(v)) - s if v else float("nan")
CMP = [("holdpg", "hold"), ("parpg", "par"), ("par", "hold"), ("hold", "def"), ("holdpg", "def"), ("parpg", "def")]
for pset in sorted({k[1] for k in R}):
    for A, B in CMP:
        pairs = []
        for (p, ps, c, s), r in sorted(R.items()):
            if ps == pset and c == f"{A}_t4" and (d := R.get((p, ps, f"{B}_t4", s))):
                pairs.append((p, r, d))
        if not pairs: continue
        st = collections.Counter()
        for p, a, b in pairs:
            st["a"] += a["result"].get("status") in SOLVED; st["b"] += b["result"].get("status") in SOLVED
            st["ca"] += a["result"].get("status") in ("crash", "killed"); st["cb"] += b["result"].get("status") in ("crash", "killed")
        ta, tb = [secs(a) for _, a, _ in pairs], [secs(b) for *_, b in pairs]
        print(f"\n== {pset} 4T {A}/{B}: 問題 {len(pairs)}、解けた {st['a']} / {st['b']}、crash・killed {st['ca']} / {st['cb']}、"
              f"秒の sgm {sgm(ta):.2f} / {sgm(tb):.2f} = {sgm(ta) / sgm(tb):.3f}")
        for p, a, b in pairs:
            x, y = secs(a), secs(b)
            if a["result"].get("status") != b["result"].get("status") or (max(x, y) >= 1 and max((x + 1) / (y + 1), (y + 1) / (x + 1)) > 1.3):
                print(f"   {p}: {a['result'].get('status')} {x:.1f}s / {b['result'].get('status')} {y:.1f}s")
