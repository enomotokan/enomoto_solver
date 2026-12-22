"""HiGHS 1.16.1 (highspy) を 1 回解く: python3 hworker.py <mps> <時間> <スレッド> [解の値のファイル]。
scripts/run_miplib_benchmark.py の worker_highs の写し (mip_rel_gap 0・ENOMOTO_BENCH_HIGHS_LOG・ENOMOTO_BENCH_HIGHS_OPT は同じ) に、
開始解 (MPS の列の順に 1 行 1 値) を setSolution で与える形を足したもの。1.16.1 は MIP で objective_bound を無視する
(「interpreted incorrectly in the MIP solver」と警告して inf に戻す) ので、打ち切り値ではなく解そのものを与える。"""
import json, os, sys, time
import highspy
mps, tl, th = sys.argv[1], float(sys.argv[2]), int(sys.argv[3])
h = highspy.Highs()
h.setOptionValue("output_flag", bool(os.environ.get("ENOMOTO_BENCH_HIGHS_LOG")))
h.setOptionValue("time_limit", tl)
h.setOptionValue("threads", th)
h.setOptionValue("mip_rel_gap", 0.0)
for kv in filter(None, os.environ.get("ENOMOTO_BENCH_HIGHS_OPT", "").split(",")):
    k, v = kv.split("=", 1)
    val = {"true": True, "false": False}.get(v.lower(), v)
    if isinstance(val, str):
        for conv in (int, float):
            try:
                val = conv(v); break
            except ValueError:
                pass
    h.setOptionValue(k, val)
h.readModel(mps)
if len(sys.argv) > 4:
    x = [float(l) for l in open(sys.argv[4]) if l.strip()]
    s = highspy.HighsSolution(); s.col_value = x; s.value_valid = True
    st = h.setSolution(s)
    print(f"proofcmp: setSolution {len(x)} 値 → {st}", file=sys.stderr, flush=True)
t = time.perf_counter()
h.run()
t = time.perf_counter() - t
info = h.getInfo()
print(json.dumps({"status": h.modelStatusToString(h.getModelStatus()), "objective": info.objective_function_value, "bound": info.mip_dual_bound,
                  "nodes": info.mip_node_count, "time": t}))
