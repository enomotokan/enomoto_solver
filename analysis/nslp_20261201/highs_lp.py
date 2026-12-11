"""HiGHS で、書き出した MIP の問題 (MipProblem::write_mps / dump_mps の形) の LP 緩和を、前処理なし・双対単体法・1 スレッドで解く。
python highs_lp.py 問題.mps [秒]。整数の印 (MARKER) の行を外した写しを作って読む。最後に結果の 1 行 (JSON) を出す。"""
import sys, json, time, os, tempfile, highspy
src, tl = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 900.0
fd, lp = tempfile.mkstemp(suffix=".mps", dir=os.path.dirname(os.path.abspath(src))); os.close(fd)
with open(src) as f, open(lp, "w") as g:
    for l in f:
        if "MARKER" not in l: g.write(l)
h = highspy.Highs()
for k, v in [("presolve", "off"), ("solver", "simplex"), ("simplex_strategy", 1), ("threads", 1), ("time_limit", tl), ("output_flag", True), ("log_dev_level", 1)]:
    h.setOptionValue(k, v)
h.readModel(lp); os.unlink(lp)
t0 = time.perf_counter(); h.run(); t = time.perf_counter() - t0
info = h.getInfo()
print(json.dumps({"time": t, "status": str(h.getModelStatus()).split(".")[-1], "obj": info.objective_function_value, "iters": int(info.simplex_iteration_count)}))
