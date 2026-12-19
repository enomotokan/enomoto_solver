"""分担表: python plan.py [分担の数 (既定 4)] [秒 (既定 60)] → shards.json。
問題 = 240 問 (analysis/combo2_20261125/s2/problems.json) と P の 58 問の和 (kinds.json にあるもの)。実行不能が既知の問題は外す。
1 問ごとに {当方, CP-SAT} × {1, 4 スレッド} × 種 1 の 4 回を同じ分担で続けて回す (機械の速さの差が比べに入らないように)。
4 回の順は問題の通し番号で入れ替える。見積り: 1 回 = 上限 + 5 秒 + 非零 100 万あたり 10 秒 (読み込み)。重い順に、いちばん軽い分担へ (LPT)。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
K = int(sys.argv[1]) if len(sys.argv) > 1 else 4
TL = int(sys.argv[2]) if len(sys.argv) > 2 else 60
KIND = json.loads((D / "kinds.json").read_text())
SOLU = json.loads((WT / "analysis/combo2_20261125/s2/solu.json").read_text())
probs = sorted(p for p, k in KIND.items() if "error" not in k and SOLU.get(p, {}).get("kind") != "inf")
groups = []
for i, p in enumerate(probs):
    runs = [(p, s, th, 1, TL) for th in (1, 4) for s in ("ours", "cpsat")]
    if i % 2:
        runs.reverse()
    est = 4 * (TL + 5 + KIND[p]["nnz"] / 1e6 * 10)
    groups.append((est, runs))
groups.sort(key=lambda g: -g[0])
shards, load = [[] for _ in range(K)], [0.0] * K
for est, runs in groups:
    j = min(range(K), key=lambda j: load[j]); shards[j] += runs; load[j] += est
(D / "shards.json").write_text(json.dumps({"shards": shards, "est_hours": [round(x / 3600, 2) for x in load]}, indent=0))
print(f"{len(probs)} 問 × 4 回 = {sum(len(s) for s in shards)} 回、{K} 分担、見積り (時間) {[round(x / 3600, 2) for x in load]}")
