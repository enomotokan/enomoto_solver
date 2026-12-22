"""ROWKEEP の比べ、P58 の分担表: python analysis/rowkeep_20261222/plan_p58.py → shards_p58.json。回すのは (作業木の根で)
  python analysis/rowkeep_20261222/run.py 0 analysis/rowkeep_20261222/shards_p58.json analysis/rowkeep_20261222/res_p58_Jhri.jsonl
- HEAD5 の依頼 (2026-12-22): 形 t (ENOMOTO_MIP_ROWKEEP=1) の採否に P58 を見る。腕は def_t1 と rkt_t1、1T・300 秒・種 1、P58 全問。
- 同じ問題の 2 腕は続けて解き、腕の順は問題ごとに入れ替える。分担は 1 つ (Jhri の台)。build は作業木の HEAD。
- ノード数は run.py が残す result.nodes にある。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
from probs import PROBS  # noqa: E402
CFGS = {"def_t1": {}, "rkt_t1": {"ENOMOTO_MIP_ROWKEEP": "1"}}
build = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
rows = []
for i, p in enumerate(PROBS):
    arms = ["def_t1", "rkt_t1"] if i % 2 == 0 else ["rkt_t1", "def_t1"]
    rows += [[p, a, 1, 300, "p58"] for a in arms]
(D / "shards_p58.json").write_text(json.dumps({"build": build, "cfgs": CFGS, "shards": [rows]}, ensure_ascii=False, indent=1))
print(build, len(rows))
