"""LCGNBR の分担を作る (analysis/alnsarm_20261213/plan.py の写し): python plan.py [分担の数 (既定 8)] → shards.json。
問題は gapb (32 問)・p58 (58 問)・lcgproof の 19 問のうち前の 2 つにないもの (重なりなし)。1 問ごとに def・k × 1T・4T × 600 秒・60 秒の 8 回 (約 2640 秒) を同じ台で回すので、
問題を名前の順に分担へ巡回で配る (各分担 12〜13 問、約 9.5 時間)。分担 K を回すのは: python run.py sK_600 def_t1,k_t1,def_t4,k_t4 1 shardK 600 と
python run.py sK_60 def_t1,k_t1,def_t4,k_t4 1 shardK 60 (run.py の shardK は この shards.json を読む)。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
g = [x for sh in json.loads((WT / "analysis/lcgprimal_20261211/shards_gapset.json").read_text())["shards"] for x in sh]
p = sorted({x[0] for s in json.loads((WT / "analysis/scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
l = sorted({x[0] for sh in json.loads((WT / "analysis/lcgproof_20261207/shards.json").read_text())["shards"] for x in sh})
probs = sorted(g) + p + [x for x in l if x not in g and x not in p]
shards = [probs[k::n] for k in range(n)]
(D / "shards.json").write_text(json.dumps({"n": n, "shards": shards}, indent=1) + "\n")
print([len(s) for s in shards])
