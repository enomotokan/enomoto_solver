"""書き出した根の LP を HiGHS (highspy 1.16.1) で解く。1 スレッド・前処理なし・双対単体法が既定で、残りの引数 `名前=値` で
HiGHS の設定を 1 つずつ変える (例: simplex_scale_strategy=0、dual_simplex_cost_perturbation_multiplier=0、
simplex_dual_edge_weight_strategy=1、simplex_crash_strategy=1、simplex_strategy=4、presolve=on)。
使い方: python -I hlp.py <LP の MPS> <秒> [名前=値 ...]
出力: 最後の行に 1 行の JSON (iters, secs, status, obj, opts)。HLP_LOG=<ファイル> で HiGHS の出力をそのまま書く。"""
import json, os, sys, time
import highspy

path, tl = sys.argv[1], float(sys.argv[2])
opts = dict(a.split("=", 1) for a in sys.argv[3:])
h = highspy.Highs()
log = os.environ.get("HLP_LOG")
h.setOptionValue("output_flag", bool(log))
if log:
    h.setOptionValue("log_to_console", False)
    h.setOptionValue("log_file", log)
base = {"presolve": "off", "solver": "simplex", "simplex_strategy": "1", "threads": "1", "time_limit": str(tl)}
base.update(opts)
for k, v in base.items():
    cur = h.getOptionValue(k)
    if isinstance(cur, bool):
        val = v.lower() in ("1", "true", "on")
    elif isinstance(cur, int):
        val = int(v)
    elif isinstance(cur, float):
        val = float(v)
    else:
        val = v
    st = h.setOptionValue(k, val)
    if st != highspy.HighsStatus.kOk:
        print(f"option {k}={v} failed: {st}", file=sys.stderr)
h.readModel(path)
lp = h.getLp()
if len(lp.integrality_):
    lp.integrality_ = []
    h.passModel(lp)
t0 = time.time()
h.run()
secs = time.time() - t0
info = h.getInfo()
print(json.dumps({"iters": info.simplex_iteration_count, "secs": round(secs, 2), "status": h.modelStatusToString(h.getModelStatus()),
                  "obj": info.objective_function_value, "opts": opts}))
