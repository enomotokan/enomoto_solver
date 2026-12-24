"""sidebyside の分担表を作る: python analysis/sidebyside_20261224/plan.py → shards.json
problems.json (rel240f の写し) の 240 問を種 20261224 の乱数で並べ替え、1 問ごとに def_t1・highs_t1・def_t4・highs_t4 の 4 本を、
同じ乱数で問題ごとに順を入れ替えて続ける。600 秒、種 1。分担は 1 つ (1 台で前から順に回す)。"""
import json, random
from pathlib import Path
D = Path(__file__).resolve().parent
P = sorted(json.loads((D / "problems.json").read_text())["all"])
rng = random.Random(20261224)
rng.shuffle(P)
rows = []
for p in P:
    cs = ["def_t1", "highs_t1", "def_t4", "highs_t4"]
    rng.shuffle(cs)
    rows += [[p, c, 1, 600] for c in cs]
(D / "shards.json").write_text(json.dumps({"shards": [rows], "order": P}, ensure_ascii=False, indent=0) + "\n")
print(len(P), "問、", len(rows), "本。初めの 5 問:", P[:5])
