"""mzzv11 が 11 個の値をなくした既定 (ENOMOTO_MIP_RMCUT) で遅いのは運か害か: python3 mzzv11.py 作業木
1T・300 秒、直列。種 1〜6 で既定 (new) と前の形 (old = ENOMOTO_MIP_RMCUT=0) を続けて走らせ、その後に種 1 で 1 個ずつ前の値に戻す (back_*)。結果は res_mzzv11.jsonl (続きから回る)。"""
import json, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; T = "ENOMOTO_T_MIP_"
OLD = {T + "PATH_STARTS": "1000", T + "NODE_FC_PATH_STARTS": "1000", T + "MCF_MAX_AGGS": "400", T + "ROOT_CUT_HIGHS_MAX_CUTS": "1000", T + "CLIQUE_MAX": "100", T + "NODE_TAB_ROWS": "50",
       T + "NODE_MAX_CUTS": "20", T + "NODE_CUT_ADAPT_DENSITY": "10", T + "CUT_MIN_ROUNDS": "8", "ENOMOTO_T_FC_ROW_FRAC": "0.7", T + "NODECNT_ROOT_PATH": "5"}
J = []
for s in range(1, 7):
    g = [["mzzv11", "ours", s, 300, "rmz_new", {}], ["mzzv11", "ours", s, 300, "rmz_old", {"ENOMOTO_MIP_RMCUT": "0"}]]
    J += g if s % 2 else g[::-1]
J += [["mzzv11", "ours", 1, 300, "rmz_back_" + k.replace(T, "").replace("ENOMOTO_T_", ""), {k: v}] for k, v in OLD.items()]
f = D / "jobs_mz_now.json"; f.write_text(json.dumps(J))
subprocess.run([sys.executable, str(D.parent / "run_dc.py"), str(f), str(D / "res_mzzv11.jsonl"), sys.argv[1]], check=True); f.unlink()
