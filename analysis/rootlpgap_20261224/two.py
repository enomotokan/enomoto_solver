"""当方の前処理の後の問題 (DUMP_PRESOLVED3) を HiGHS に渡し、HiGHS の前処理をさらにかけた LP の値を、規則を切って比べる。
python3 two.py 問題 [切るビット,..]"""
import json, os, subprocess, sys, highspy
from pathlib import Path
M = Path(__file__).resolve().parents[2]; WT = os.environ.get("WT", "/home/user/es_g5b"); T = Path("/tmp/claude-0/s/626640800549/scratchpad")
p = sys.argv[1]; f = T / f"d3_{p}.mps"
if not f.exists():
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{WT}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED3=str(f), ENOMOTO_MIP_DEBUG_STOP_PRESOLVED="1")
    subprocess.run([sys.executable, f"{WT}/scripts/run_miplib_benchmark.py", "--worker-ours", str(M / ".miplib_cache" / f"{p}.mps"), "--time-limit", "120", "--threads", "1"], env=e, capture_output=True, timeout=300)
assert f.exists(), "書き出しがない"
def go(off, pre=True):
    h = highspy.Highs()
    for k, v in (("output_flag", False), ("threads", 1), ("presolve_rule_off", off)): h.setOptionValue(k, v)
    assert h.readModel(str(f)) == highspy.HighsStatus.kOk
    if pre:
        assert h.presolve() == highspy.HighsStatus.kOk; lp = h.getPresolvedLp()
    else: lp = h.getLp()
    lp.integrality_ = []; g = highspy.Highs(); g.setOptionValue("output_flag", False); g.setOptionValue("threads", 1); g.setOptionValue("time_limit", 120.0); g.passModel(lp); g.run()
    return lp.num_row_, lp.num_col_, len(lp.a_matrix_.index_), g.getInfo().objective_function_value
print("当方のまま", go(0, False)); print("+HiGHS", go(0))
for b in (sys.argv[2].split(",") if len(sys.argv) > 2 else []): print("off", b, go(sum(1 << int(x) for x in b.split("+"))))
