"""種 3・4 の追加の作業表を作る (HEAD5 の依頼、2026-12-23、SBQUOT): python3 gen_s34.py
- 腕・札・環境変数・300 秒・1T は jobs_t1_{A,B}.json の種 1 と同じで、種だけ変える。
- FVQq が種 3〜10 で計測中の 6 問 (SKIP) は除く。まとめで res_seeds_FVQq.jsonl の種 3・4 を足す。
- 同じ (問題, 種) の pre・post は続けて回す。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
SKIP = {"timtab1", "mc11", "swath1", "noswot", "mik-250-20-75-4", "eil33-2"}
J1 = [j for k in "AB" for j in json.load(open(D / f"jobs_t1_{k}.json")) if j[2] == 1 and j[0] not in SKIP]
for s in (3, 4):
    J = [[j[0], j[1], s, *j[3:]] for j in J1]
    json.dump(J, open(D / f"jobs_t1_s{s}.json", "w"))
    print(s, len(J), "本", len({j[0] for j in J}), "問")
