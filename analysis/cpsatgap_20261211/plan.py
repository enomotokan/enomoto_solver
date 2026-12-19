"""分担表: python plan.py [分担の数 (既定 4)] [秒 (既定 600)] → shards.json。
問題 = CP-SAT が解けて当方がまだ解けない 27 問 (親 HEAD5 の指定、2026-12-11)。種 1〜3、4 スレッド。
同じ (問題, 種) の {当方, CP-SAT} の 2 回は同じ分担で続けて回す (台の速さの差が比べに入らないように。順は組ごとに入れ替える)。
見積り: 1 回 = 上限 + 5 秒 + 非零 100 万あたり 10 秒 (読み込み)。重い順に、いちばん軽い分担へ (LPT)。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
K = int(sys.argv[1]) if len(sys.argv) > 1 else 4
TL = int(sys.argv[2]) if len(sys.argv) > 2 else 600
P = """academictimetablesmall gfd-schedulen180f7d50m30k18 cryptanalysiskb128n5obj16 neos-3656078-kumeu physiciansched3-3 rail01 rail02
neos-5104907-jarama ns1644855 square47 splice1k1 neos-3216931-puriri supportcase10 map16715-04 brazil3 neos-5107597-kakapo irish-electricity
traininstance2 neos-2746589-doon atlanta-ip proteindesign121hz512p9 supportcase18 opm2-z10-s4 map10 proteindesign122trx11p8 neos-4338804-snowy trento1""".split()
KIND = json.loads((D.parent / "cpsat_20261202/kinds.json").read_text())
groups = []
i = 0
for p in P:
    for seed in (1, 2, 3):
        runs = [(p, s, 4, seed, TL) for s in ("ours", "cpsat")]
        if i % 2:
            runs.reverse()
        i += 1
        groups.append((2 * (TL + 5 + KIND[p]["nnz"] / 1e6 * 10), runs))
groups.sort(key=lambda g: -g[0])
shards, load = [[] for _ in range(K)], [0.0] * K
for est, runs in groups:
    j = min(range(K), key=lambda j: load[j]); shards[j] += runs; load[j] += est
(D / "shards.json").write_text(json.dumps({"shards": shards, "est_hours": [round(x / 3600, 2) for x in load]}, indent=0))
print(f"{len(P)} 問 × 種 3 × 2 = {sum(len(s) for s in shards)} 回、{K} 分担、見積り (時間) {[round(x / 3600, 2) for x in load]}")
