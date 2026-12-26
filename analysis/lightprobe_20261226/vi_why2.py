"""実物のプロービングを回し直させる札で前処理を走らせ、VI が固定した列のうち前処理の終わりに固定・消去されている数を見る。python3 vi_why2.py 置き場所 作業木 出力先 問題"""
import json, os, re, subprocess, sys
from pathlib import Path
sys.path.insert(0, "/home/user/enomoto_solver/scripts"); import run_miplib_benchmark as rb, highspy, numpy as np
D, WT, O, P = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]), sys.argv[4]
def bd(f): h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); lp = h.getLp(); return np.array(lp.col_lower_), np.array(lp.col_upper_), np.array([int(t) for t in lp.integrality_])
l, u, I = bd(D / f"{P}.base.mps"); a, b, _ = bd(D / f"{P}.vi.mps"); VF = (I == 1) & (l == 0) & (u == 1) & (a == b); print("VI の固定", VF.sum())
SETS = {"旧": (("既定", {}), ("PREMARG の g なし", {"ENOMOTO_MIP_PREMARG": "rdcvsp"}), ("PREMARG 切", {"ENOMOTO_MIP_PREMARG": "0"}), ("PREMARG 切・巡の上限なし", {"ENOMOTO_MIP_PREMARG": "0", "ENOMOTO_MIP_PRBCMP_CAP": "0"}), ("PREMARG の g なし・Q なし", {"ENOMOTO_MIP_PREMARG": "rdcvsp", "ENOMOTO_MIP_PRELCG": "APJUK"})),
        # 診断用の作業木 (VIWHY を足したもの) だけ: k = 含意をかけ直しに引き継ぐ、p = 巡ごとに見つけた含意を定義域に足す、f = 含意が増えたら次の巡へ
        "新": tuple((f"VIWHY={v}", {"ENOMOTO_MIP_VIWHY": v}) for v in ("0", "k", "p", "kp", "kpf")) + (("VIWHY=kp・PREMARG の g なし", {"ENOMOTO_MIP_VIWHY": "kp", "ENOMOTO_MIP_PREMARG": "rdcvsp"}), ("VIWHY=kpf・巡の上限なし", {"ENOMOTO_MIP_VIWHY": "kpf", "ENOMOTO_MIP_PRBCMP_CAP": "0"}))}
for nm, e in SETS[sys.argv[5] if len(sys.argv) > 5 else "旧"]:
    f = O / "x.edges"; g = O / "x.pre3.mps"; [x.unlink(missing_ok=True) for x in (f, g)]
    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DIAG_PREDUMP=str(f), ENOMOTO_T_MIP_DIAG_PREDUMP_MAX_EDGES="20000000", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(g), **e)
    r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", str(rb.fetch(P, Path("/home/user/enomoto_solver/.miplib_cache"))), "--time-limit", "600", "--threads", "1"], env=env, cwd=WT, capture_output=True, text=True, timeout=1500); t = r.stdout + r.stderr
    print("==", nm); [print("  ", re.sub(r"^MIP: ", "", x)[:260]) for x in t.splitlines() if re.search(r"VIWHY|PRELCG P: |PRELCG P pass|again after prob.*(skip|stop|round)|presolve finished", x)]
    C = {int(q[1]): q for q in (x.split() for x in open(f)) if q[0] == "C"}; ok = lambda j: C[j][6] != "1" or C[j][4] == C[j][5] or float(C[j][4]) == float(C[j][5])
    print("   VI の固定のうち終わりに固定・消去", sum(ok(j) for j in np.flatnonzero(VF)), "/", VF.sum(), "残った自由な 0-1 列", sum(q[6] == "1" and float(q[4]) == 0 and float(q[5]) == 1 for q in C.values()), next(x.strip() for x in open(f) if x[0] == "H"), flush=True)
