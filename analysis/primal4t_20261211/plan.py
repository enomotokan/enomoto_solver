"""分担表を作る: python analysis/primal4t_20261211/plan.py [分担の数 (既定 5)] → shards.json。
- 46 問 (problems.json) × {v021, def} × 4 スレッド × 種 1〜3、上限 600 秒 = 276 回。
- 分担は問題ごと (同じ問題の 6 回は同じ分担で続けて回す)。同じ (問題, 種) の 2 腕は続けて回す (同じ機械で測るため)。
  腕の順は (問題, 種) の通し番号で入れ替える。
- 見積り: rel240c (analysis/rel240c_20261204) の同じ (問題, 腕) の 4T の実時間。行がなければ 630 秒。
- 問題を見積りの大きい順に、そのとき積んだ見積りがいちばん小さい分担へ入れる (LPT)。"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
K = int(sys.argv[1]) if len(sys.argv) > 1 else 5
TL, SEEDS = 600, (1, 2, 3)
PJ = json.loads((D / "problems.json").read_text())
PR = PJ["nosol"] + PJ["far10"] + PJ["worse021"]
W = {}
for f in glob.glob(str(D.parent / "rel240c_20261204" / "res_s*.jsonl")):
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r.get("wall") and r["cfg"].endswith("_t4"):
                W[(r["problem"], r["cfg"])] = min(r["wall"], TL + 30.0)
units = []
n = 0
for p in PR:
    runs = []
    for s in SEEDS:
        cf = ["v021_t4", "def_t4"] if n % 2 == 0 else ["def_t4", "v021_t4"]
        n += 1
        runs += [[p, c, s, TL] for c in cf]
    units.append((sum(W.get((p, c), TL + 30.0) for p, c, _, _ in runs), runs))
units.sort(key=lambda u: -u[0])
sh = [[] for _ in range(K)]; load = [0.0] * K
for w, runs in units:
    k = min(range(K), key=lambda j: load[j])
    sh[k] += runs; load[k] += w
json.dump({"shards": sh, "est_hours": [round(x / 3600, 2) for x in load]}, open(D / "shards.json", "w"))
print(f"{K} 分担、{sum(len(s) for s in sh)} 回、見積り (時間):", [round(x / 3600, 2) for x in load])
for k in range(K): print(k, sorted({r[0] for r in sh[k]}))
