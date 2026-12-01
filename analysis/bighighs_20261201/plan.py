"""大きい問題で HiGHS に対する優位が小さくなる原因の調べ (2026-12-01、利用者の依頼): 問題を選び、分担を作る。
使い方: python plan.py K (K = 分担の数) → probs.json (問題・nnz・前の時間比) と shards.json。
選び方: analysis/vshighs_20261117 (0.1.9 対 HiGHS 1.15.1、4T、P 60 秒・Mittelmann 600 秒) で、どちらかが解けた問題を元の非零の数
(analysis/presize240_20261127/res.jsonl の orig.nnz) で 4 等分した最大の 4 分の 1 + 既知の例 (ns1644855・highschool1-aigio)。
見積りは前の計測の当方 + HiGHS の秒 (P の問題は 600 秒の上限で解けなかったら 600 と見る)。同じ問題は同じ分担 (同じ機械) で当方と HiGHS を回す。"""
import json, glob, math, collections, sys
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
K = int(sys.argv[1])
nnz = {}
for l in open(A / "presize240_20261127/res.jsonl"):
    d = json.loads(l); nnz[d["problem"]] = d["orig"]["nnz"]
R = collections.defaultdict(list)
for f in glob.glob(str(A / "vshighs_20261117/res_*.jsonl")):
    for l in open(f):
        d = json.loads(l); r = d["result"]; tl = d.get("tl", 600)
        ok = r["status"] in ("optimal", "Optimal")
        R[(d["problem"], d["cfg"])].append((min(r.get("time", tl), tl) if ok else tl, ok, tl))
rows = []
for p in sorted(set(p for p, c in R)):
    a, b = R[(p, "def")], R[(p, "highs")]
    if not a or not b or p not in nnz: continue
    if not (any(x[1] for x in a) or any(x[1] for x in b)): continue
    g = lambda xs: math.exp(sum(math.log(x[0] + 1) for x in xs) / len(xs))
    est = lambda xs: max(x[0] if x[1] else 600 for x in xs)
    rows.append({"problem": p, "nnz": nnz[p], "ratio": round(g(a) / g(b), 3), "est": est(a) + est(b)})
rows.sort(key=lambda r: r["nnz"])
n = len(rows)
top = rows[3 * n // 4:]
for p in ("ns1644855", "highschool1-aigio"):
    top.append({"problem": p, "nnz": nnz[p], "ratio": None, "est": 1200})
(D / "probs.json").write_text(json.dumps({"n_all": n, "nnz_min": top[0]["nnz"], "probs": top}, indent=1, ensure_ascii=False))
sh = [[] for _ in range(K)]; load = [0.0] * K
for r in sorted(top, key=lambda r: -r["est"]):
    i = load.index(min(load)); load[i] += r["est"]
    sh[i] += [[r["problem"], "ours", 1, 600], [r["problem"], "highs", 1, 600]]
(D / "shards.json").write_text(json.dumps({"shards": sh, "est_h": [round(x / 3600, 2) for x in load]}, ensure_ascii=False))
print(len(top), "問", [round(x / 3600, 2) for x in load])
