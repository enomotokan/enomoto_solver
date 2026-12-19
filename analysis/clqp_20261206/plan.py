"""分担表: python analysis/clqp_20261206/plan.py [分担の数] → shards.json (analysis/candp2_20261203/plan.py の写し。見積りは candp2 の def の実時間)
(analysis/candp_20261203/plan.py の写しを、見積りの元だけ直したもの)。
- P = MIPLIB の 58 問 (analysis/cbcimpl_20261029/probs.py) × 種 1〜3 × cfg.py の全設定 (1T・4T)、60 秒。
- 同じ (問題, 種) の全設定 (1T・4T とも) は同じ分担で続けて解く (組)。組の中の順は組ごとに回して入れ替える。
- 見積り (1 回、秒): analysis/candp_20261203 の既定 (def_t1・def_t4) の同じ (問題, 種) の実時間 (wall)、
  行がなければ 60 + 8。試作も同じとみる。
- 組を見積りの大きい順に、そのとき積んだ見積りがいちばん小さい分担へ入れる (LPT)。
- 遅い台: 環境変数 CANDP2_SLOW="K:倍率,..." (例 "0:1.25") の分担は、積んだ見積りに倍率を掛けて比べる (J4XT: GGo5 は 20〜25% 遅い)。
  est_hours は倍率を掛けた後の値。"""
import os
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D)); sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import cfg  # noqa: E402
from probs import PROBS  # noqa: E402
NS = int(sys.argv[1]) if len(sys.argv) > 1 else 13
TL = 60
W = {}
for f in glob.glob(str(D.parent / "candp2_20261203" / "res_s*.jsonl")):
    for l in open(f, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r["cfg"] in ("def_t1", "def_t4") and r.get("wall"):
                W[(r["problem"], r["cfg"][-2:], r["seed"])] = r["wall"]
def est(p, c, s): return W.get((p, c[-2:], s), TL + 8.0)
CF = list(cfg.PLAN)
groups = {(p, s): [(p, c, s) for c in CF[(i + s) % len(CF):] + CF[:(i + s) % len(CF)]] for i, p in enumerate(PROBS) for s in (1, 2, 3)}
gl = sorted(groups.items(), key=lambda kv: -sum(est(*t) for t in kv[1]))
SLOW = {int(a): float(b) for a, b in (x.split(":") for x in os.environ.get("CANDP2_SLOW", "").split(",") if x)}
sp = [SLOW.get(j, 1.0) for j in range(NS)]
load = [0.0] * NS; shards = [[] for _ in range(NS)]
for _, ts in gl:
    i = min(range(NS), key=lambda j: (load[j] + sum(est(*t) for t in ts)) * sp[j]); shards[i] += [list(t) + [TL] for t in ts]; load[i] += sum(est(*t) for t in ts)
known = sum(1 for p in PROBS for th in ("t1", "t4") for s in (1, 2, 3) if (p, th, s) in W)
(D / "shards.json").write_text(json.dumps({"shards": shards, "est_hours": [round(x * f / 3600, 2) for x, f in zip(load, sp)], "build": cfg.BUILD}, indent=0))
print(f"{len(PROBS)} 問 × 種 3 × {len(CF)} 設定 = {sum(len(s) for s in shards)} 回、{NS} 分担、見積りのある (問題, スレッド, 種) {known} / {len(PROBS) * 6}、"
      f"見積り (時間、遅い台の倍率込み) 各 {min(x*f for x,f in zip(load,sp))/3600:.2f}〜{max(x*f for x,f in zip(load,sp))/3600:.2f}、計 {sum(load)/3600:.1f}")
