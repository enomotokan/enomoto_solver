"""分担表 (POLISH_IPM の P の計測): python plan.py [分担の数 (既定 4)] → shards.json。
P = MIPLIB の 58 問 × 種 1〜3 × cfg.py の全設定 (1・2・4 スレッドの既定と I)、60 秒。計 1044 回。
同じ (問題, 種, スレッド) の 2 つの設定は同じ分担で続けて解き、順は組ごとに入れ替える。重い組から、軽い分担へ配る。
見積り (1 回、秒): analysis/final_20261118 の P の def (4 スレッド)・def_t1 の同じ (問題, 種) の時間 (解けなければ 60)、2 スレッドは 4 スレッドと同じとみる、+ 待ち 8 秒。"""
import json, glob, sys
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parents[1]
sys.path.insert(0, str(D)); sys.path.insert(0, str(A / "cbcimpl_20261029"))
from cfg import CFGS  # noqa: E402
from probs import PROBS  # noqa: E402
NS = int(sys.argv[1]) if len(sys.argv) > 1 else 4
TL = 60
def solved(r): return str(r["result"].get("status", "")).lower() in ("optimal", "infeasible")
T = {}
for f in glob.glob(str(A / "final_20261118" / "res_P_s*.jsonl")):
    for l in open(f):
        if l.strip():
            r = json.loads(l)
            if r["cfg"] in ("def", "def_t1"):
                T[(r["problem"], "t1" if r["cfg"] == "def_t1" else "t4", r["seed"])] = min(r["result"]["time"], TL) if solved(r) else TL
def est(p, c, s): return T.get((p, "t1" if c.endswith("_t1") else "t4", s), TL) + 8
groups = []
for i, p in enumerate(PROBS):
    for s in (1, 2, 3):
        for th in ("t1", "t2", "t4"):
            cf = [c for c in CFGS if c.endswith(th)]
            r = (i + s) % len(cf)
            groups.append([[p, c, s, TL] for c in cf[r:] + cf[:r]])
groups.sort(key=lambda g: -sum(est(p, c, s) for p, c, s, _ in g))
load = [0.0] * NS; shards = [[] for _ in range(NS)]
for g in groups:
    k = min(range(NS), key=lambda j: load[j]); shards[k] += g; load[k] += sum(est(p, c, s) for p, c, s, _ in g)
(D / "shards.json").write_text(json.dumps({"shards": shards, "est_hours": [round(x / 3600, 2) for x in load]}, indent=0))
print(f"shards.json: {len(PROBS)} 問 × 種 3 × {len(CFGS)} 設定 = {sum(len(s) for s in shards)} 回、{NS} 分担、見積り (時間) {[round(x / 3600, 2) for x in load]}")
