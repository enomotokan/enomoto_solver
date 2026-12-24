"""b1 の追加候補の命令数: python3 mkjobs9.py → jobs9.json (../sweep_lp/run_ir.py で回し、../sweep_lp/ir_sum.py で集計)
sp0 = 行数の境 `SPARSE_PATH_MIN_M` 300 を外す (行の少ない問題で)、te10 = 部分 tau の辺の打ち切り 0.25 → 0.10 (行の多い問題で)。
ノードの上限は 1T 種 3 の既定 (res4.jsonl) の 1 秒あたりのノード数 × 8 秒 (その全ノード数を超えない)。"""
import json
N = {r["problem"]: r["result"] for r in map(json.loads, open("res2.jsonl")) if r["tag"].endswith("_def") and r["seed"] == 3}
SP = ["mas76", "pk1", "neos5", "noswot", "timtab1", "mik-250-20-75-4", "bppc4-08", "misc07", "rout", "10teams", "blend2", "assign1-5-8"]
TE = ["neos-827175", "neos-860300", "neos-911970", "30n20b8", "qiu", "physiciansched6-2", "roll3000", "ns1116954"]
J = []
for P, a, e in ((SP, "sp0", {"ENOMOTO_T_SPARSE_PATH_MIN_M": "0"}), (TE, "te10", {"ENOMOTO_T_PARTIAL_TAU_EDGE": "0.10"})):
    for p in P:
        r = N.get(p)
        if r is None: print("なし", p); continue
        nl = {"ENOMOTO_MIP_NODE_LIMIT": str(max(1, int(r["nodes"] / r["time"] * 8)))} if r["time"] > 8 else {}
        J += [[p, 3, 600, "def", 1, nl], [p, 3, 600, a, 1, {**e, **nl}]]
json.dump(J, open("jobs9.json", "w")); print(len(J), [(j[0], j[5]) for j in J[::2]])
