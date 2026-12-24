"""本計測の作業表を作る (HEAD5 の指示 2026-12-24 00:38 UTC に合わせて、選びの計測は省く)。python3 gen.py
- 働く問題 (1T の結果から決める。1T は決定的):
  - 候補ごとに、oneback の 1T の表 p・表 b (先端と 1 件だけ戻した形) で道筋が動いた問題。
    道筋が動いた = 両方解けてノード数か目的値が違う、片方だけ解けた、両方時間切れで根の値か最初の解の目的値が違う。
  - tonight4 (4 件を全部戻した形と先端) の種 3・4 で新しく動いた問題 (oneback の表のどれにも入らないもの) は、どの候補が働いたかわからないので、両方に入れる。
- 腕 (札 es_{腕}): A・B = 土台 (tonight4 の pre_env.json)、p = 土台から PLSB=gxu を外す、b = 土台から PRBSIMPLE=fcn・IBYLD=0 を外す。
- 表 b 段: b の働く問題 × 腕 A・B・b (p でも働く問題には p も足し、A・B を共用する)。
- 表 p 段: p だけで働く問題 × 腕 A・B・p。問題で半分 (h1・h2) に切る。
- 4T・300 秒。種は 6・7・8 を先に、9・10 を後に。同じ (問題, 種) の全腕を続けて回し、腕の順は (問題, 種) ごとにずらす。"""
import json, glob
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parent
def load(fs):
    R = {}
    for f in fs:
        for l in open(f):
            r = json.loads(l)
            if r.get("threads", 1) != 1: continue
            th, arm = r["tag"].rsplit("_", 1); x = r["result"]
            R.setdefault(th, {}).setdefault(r["problem"], {}).setdefault(r["seed"], {})[arm] = (
                x.get("status") == "optimal", x.get("nodes"), x.get("objective"),
                x.get("root_bound"), x.get("root_lp_value"), x.get("first_solution_objective"))
    return R
def moved(a, b):
    if a[0] and b[0]: return a[1:3] != b[1:3]
    if a[0] != b[0]: return True
    return a[3:] != b[3:]
def works(S): return any(moved(v["pre"], v["post"]) for v in S.values() if len(v) == 2)
O = load(glob.glob(str(A / "oneback_20261223/res_[bhpw]_*.jsonl")))
W = {th: {p for p, S in O[th].items() if works(S)} for th in ("obp", "obb", "obh", "obw")}
T = load(glob.glob(str(A / "tonight4_20261223/res_t1_*.jsonl")))["n4"]
for p, S in load([A / "oneback_20261223/res_seeds_FVQq.jsonl"])["sd"].items():
    for s in (3, 4):
        if s in S: T.setdefault(p, {})[s] = S[s]
new = {p for p, S in T.items() if any(moved(S[s]["pre"], S[s]["post"]) for s in (3, 4) if s in S and len(S[s]) == 2)} - set().union(*W.values())
WB = sorted(W["obb"] | new); WP = sorted(W["obp"] | new)
PRE = json.load(open(A / "tonight4_20261223/pre_env.json"))
ENV = {"A": PRE, "B": PRE, "p": {k: v for k, v in PRE.items() if k != "ENOMOTO_MIP_PLSB"},
       "b": {k: v for k, v in PRE.items() if k not in ("ENOMOTO_MIP_PRBSIMPLE", "ENOMOTO_MIP_IBYLD")}}
def jobs(probs, armsof, seeds):
    J = []; k = 0
    for s in seeds:
        for p in probs:
            arms = armsof(p); r = k % len(arms); k += 1
            for a in arms[r:] + arms[:r]: J.append([p, "ours", s, 300, f"es_{a}", ENV[a]])
    return J
ponly = [p for p in WP if p not in WB]
h1, h2 = ponly[0::2], ponly[1::2]
for tag, seeds in (("s678", (6, 7, 8)), ("s910", (9, 10))):
    out = {f"jobs_b_{tag}.json": jobs(WB, lambda p: ["A", "B", "b"] + (["p"] if p in WP else []), seeds),
           f"jobs_p_{tag}_h1.json": jobs(h1, lambda p: ["A", "B", "p"], seeds),
           f"jobs_p_{tag}_h2.json": jobs(h2, lambda p: ["A", "B", "p"], seeds)}
    for f, J in out.items(): json.dump(J, open(D / f, "w")); print(f, len(J))
json.dump({"b": WB, "p": WP, "h": sorted(W["obh"] | new), "w": sorted(W["obw"] | new), "new34": sorted(new)}, open(D / "works.json", "w"), indent=1)
print("b", len(WB), WB); print("p", len(WP), "(p だけ", len(ponly), ")"); print("種 3・4 で新しく動いた", sorted(new))
