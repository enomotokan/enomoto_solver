"""潜りを短くする腕の害を見る作業表を作る (jobs_safe_t1/t4.json、jobs_pos_t4.json)。
対象の規則 (腕の結果を見る前に決めた): P58 (analysis/lcggain_20261208/p58.json) のうち、analysis/total_20261225/res_total.jsonl の `new` (種 1) で
1T か 4T のどちらかが 1 万ノード以上、かつどちらかで 300 秒以内に最適。pos = 既定だけに ENODE の記録を付け、処理したノードの下界の位置を見る走 (秒の比べに使わない)。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parent
P = set(json.loads((A / "lcggain_20261208/p58.json").read_text())); N = {}
for l in open(A / "total_20261225/res_total.jsonl"):
    r = json.loads(l)
    if r["a"] == "new" and r["s"] == 1 and r["p"] in P: N.setdefault(r["p"], []).append(r["result"])
S = sorted(p for p, v in N.items() if max(q.get("nodes") or 0 for q in v) >= 10000 and any(q["status"] == "optimal" for q in v))
ARM = {"def": {}, "p10": {"ENOMOTO_T_MIP_HGS_PLUNGE_NODES": "10"}, "w0p10": {"ENOMOTO_T_MIP_HGS_PLUNGE_NODES": "10", "ENOMOTO_T_MIP_EST_W": "0"}}
print(len(S), S)
for th in (1, 4):
    J = []
    for i, p in enumerate(S):
        a = list(ARM); a = a[i % 3:] + a[:i % 3]
        J += [[f"safe{th}_{x}", p, "ours", 1, 300, {**ARM[x], "ENOMOTO_MIP_LBNODE_DIAG": "1"}] for x in a]
    (D / f"jobs_safe_t{th}.json").write_text(json.dumps(J, indent=0))
L = {"ENOMOTO_MIP_LBNODE_DIAG": "1", "ENOMOTO_MIP_TCTRACE": "1", "ENOMOTO_MIP_TREE_LOG": "1"}
(D / "jobs_pos_t4.json").write_text(json.dumps([["pos4_def", p, "ours", 1, 300, L] for p in ["rocI-4-11", "mcsched", "supportcase40", "roll3000", "timtab1", "noswot"]], indent=0))
