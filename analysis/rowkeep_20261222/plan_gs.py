"""既定の候補 2 つを HiGHS に負けている問題で見る分担表: python analysis/rowkeep_20261222/plan_gs.py → shards_gs.json。回すのは (ec7f03d696 の作業木の根で)
  OPENBLAS_NUM_THREADS=1 PYTHONPATH=<作業木>/python python3 analysis/rowkeep_20261222/run.py 0 analysis/rowkeep_20261222/shards_gs.json <結果>
- HEAD5 の依頼 (2026-12-22): 問題は gapsplit_20261221 で HiGHS が解いて当方が遅い / 解けない 60 問 (summ.json の kind highs_solved) のうち、
  P58 (analysis/cbcimpl_20261029/probs.py) に入っていない 39 問。
- 腕は def_t1 (既定) と both_t1 (ENOMOTO_MIP_ROWKEEP=1 + ENOMOTO_T_CUTSEL_MIN_REL=0)。1T・300 秒・種 1、版 ec7f03d696。
- 同じ問題の 2 腕は続けて解き、腕の順は問題ごとに入れ替える。分担は 1 つ (GGo5 の台)。
- 根の下界・ノード数・最終の上下界は run.py が残す result.root_bound・result.nodes・result.objective・result.bound にある。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
CFGS = {"def_t1": {}, "both_t1": {"ENOMOTO_MIP_ROWKEEP": "1", "ENOMOTO_T_CUTSEL_MIN_REL": "0"}}
build = "ec7f03d69"
summ = json.loads((WT / "analysis/gapsplit_20261221/summ.json").read_text())
probs = [e["problem"] for e in summ if e["kind"] == "highs_solved" and e["problem"] not in PROBS]
rows = []
for i, p in enumerate(probs):
    arms = ["def_t1", "both_t1"] if i % 2 == 0 else ["both_t1", "def_t1"]
    rows += [[p, a, 1, 300, "gs"] for a in arms]
(D / "shards_gs.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": [rows]}, ensure_ascii=False, indent=1))
print(build, len(probs), len(rows))
