"""計画: python plan.py → plan.json。
cpsat_20261202 で回した 249 問のうち、整数だけ (kinds.json の kind が bin・int) の 87 問。
1 問ごとに {ours (当方の既定 1 スレッド), exact_lp (Exact 既定、LP あり), exact_nolp (Exact、LP なし)} × 種 1、60 秒。
1 台で回す (同じ問題の 3 回は続けて同じ台。順は問題ごとに入れ替える)。"""
import glob, json
from pathlib import Path
D = Path(__file__).resolve().parent
C = D.parent / "cpsat_20261202"
K = json.loads((C / "kinds.json").read_text())
ps = set()
for f in glob.glob(str(C / "res_s*.jsonl")):
    for l in open(f):
        if l.strip():
            ps.add(json.loads(l)["problem"])
P = sorted(p for p in ps if K[p]["kind"] in ("bin", "int"))
S = ["ours", "exact_lp", "exact_nolp"]
plan = []
for i, p in enumerate(P):
    for j in range(3):
        plan.append([p, S[(i + j) % 3], 1, 1, 60])
(D / "plan.json").write_text(json.dumps({"problems": P, "runs": plan}, indent=0))
print(len(P), len(plan))
