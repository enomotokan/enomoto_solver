"""前処理の後の問題を HiGHS で解き、整数解を診断用のデバッグ解として置く: python3 dbgsol.py <置き場> <並列> <HiGHS の秒> <問題,... か all>
(analysis/pathcut_20261225/dbgsol.py と同じやり方。MIR2_LIB・MIR2_INST は run.py と同じ)"""
import os, subprocess, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import highspy
R = Path(__file__).resolve().parents[3]; OUT = Path(sys.argv[1]); OUT.mkdir(exist_ok=True)
P = (R / "analysis/lbgap3_20261228/names256.txt").read_text().split() if sys.argv[4] == "all" else sys.argv[4].split(",")
def one(p):
    if (OUT / f"{p}.txt").exists(): return
    with tempfile.TemporaryDirectory(dir=OUT.parent) as t:
        f = f"{t}/pre.mps"; env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(PYTHONPATH=os.environ["MIR2_LIB"], OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=f, ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1")
        try: subprocess.run([sys.executable, str(R / "scripts/enomoto_mip_cli.py"), os.environ["MIR2_INST"] + f"/{p}.mps.gz", "--time-limit", "300", "--threads", "1"], capture_output=True, env=env, timeout=400)
        except subprocess.TimeoutExpired: print(p, "前処理が時間切れ", flush=True); return
        if not os.path.exists(f): print(p, "書き出しなし", flush=True); return
        h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", float(sys.argv[3])); h.readModel(f); h.run()
        if h.getInfo().primal_solution_status != 2: print(p, "解なし", flush=True); return
        x = list(h.getSolution().col_value); g = h.getLp().integrality_
        x = [float(round(v)) if i < len(g) and str(g[i]).endswith("kInteger") else v for i, v in enumerate(x)]
        (OUT / f"{p}.txt").write_text("\n".join(map(repr, x)) + "\n"); print(p, h.getModelStatus(), h.getInfo().objective_function_value, flush=True)
if __name__ == "__main__":
    with ProcessPoolExecutor(int(sys.argv[2])) as ex: list(ex.map(one, P))
