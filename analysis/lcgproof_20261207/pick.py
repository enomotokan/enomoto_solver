"""問題選び: python analysis/lcgproof_20261207/pick.py → picked.json と標準出力の表。
- 元: analysis/rel240c_20261204 (240 問、種 1、600 秒、def_t1・def_t4) と analysis/prelcg_wide_20261206/res_s0.jsonl (P 58 問、種 1〜3、60 秒、def_t1・def_t4)。
- 既定 (def) の 1 回が「証明が主」: 最後の暫定解の改善の時刻 ≤ 0.2 × 全体の秒、かつ (解けた、または上限で止まり、暫定解が既知の最適値に等しい = 下界だけが残った)。
- 全体の秒が 3 秒未満の回は数えない (証明の秒が測れない)。"""
import json, glob, collections, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
SOLU = {}
for f in (WT / "analysis/rel240c_20261204/solu.json", WT / "analysis/candp2_20261203/solu.json"):
    for k, v in json.loads(f.read_text()).items(): SOLU.setdefault(k, v)
def same(a, b): return abs(a - b) <= 1e-6 * max(1.0, abs(a), abs(b))
rows = []
for f in glob.glob(str(WT / "analysis/rel240c_20261204/res_s*.jsonl")) + [str(WT / "analysis/prelcg_wide_20261206/res_s0.jsonl")]:
    for l in open(f):
        if not l.strip(): continue
        r = json.loads(l)
        if r["cfg"] not in ("def_t1", "def_t4"): continue
        rows.append((f.split("/")[-2][:6], r))
S = collections.defaultdict(list)
for src, r in rows:
    x = r["result"]; st = str(x.get("status") or "").lower(); T = min(x.get("time") or r["tl"], r["tl"]); tr = x.get("trace") or []
    last = tr[-1][0] if tr else (x.get("first_solution_time") or 0.0)
    so = SOLU.get(r["problem"], {}); obj = x.get("objective")
    solved = st in ("optimal", "infeasible") and T <= r["tl"] + 1e-6
    boundonly = st == "time_limit" and obj is not None and so.get("kind") == "opt" and same(obj, so["value"])
    if T < 3: continue
    proof = (solved or boundonly) and (st == "infeasible" or last <= 0.2 * T)
    S[r["problem"]].append(dict(src=src, cfg=r["cfg"], seed=r["seed"], tl=r["tl"], T=round(T, 1), last=round(last, 1), st=st[:4], proof=proof, solved=solved, bo=boundonly))
out = []
for p, L in sorted(S.items()):
    n = sum(e["proof"] for e in L)
    if n * 2 >= len(L) and n >= 1:
        out.append(dict(problem=p, n_proof=n, n_runs=len(L), runs=L))
for e in out:
    print(f"{e['problem']:28s} 証明が主 {e['n_proof']}/{e['n_runs']}  " + " ".join(f"{r['src']}:{r['cfg'][-2:]}s{r['seed']}:{r['st']}:{r['last']}/{r['T']}" for r in e["runs"][:6]))
print(len(out), "問")
(D / "cand.json").write_text(json.dumps(out, ensure_ascii=False, indent=0))
