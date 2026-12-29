"""1 回だけ解いて JSON を 1 行出す: python worker.py ours|highs MPS 秒 スレッド 相対ギャップ
読み込みは時間に入れない (scripts/run_miplib_benchmark.py の worker と同じ)。違いは相対ギャップを両方に渡すことだけ。
絶対ギャップと乱数の種は、HiGHS は既定 (1e-6・0) のまま。ENOMOTO の種は環境変数 ENOMOTO_T_MIP_SEED (run.py が 1 を置く)。"""
import json, sys, time
from pathlib import Path
who, mps, tl, th, gap = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
if who == "highs":
    import highspy
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("time_limit", tl); h.setOptionValue("threads", th); h.setOptionValue("mip_rel_gap", gap)
    if h.readModel(mps) == highspy.HighsStatus.kError: sys.exit("HiGHS が読めない: " + mps)
    t = time.perf_counter(); h.run(); t = time.perf_counter() - t; i = h.getInfo(); s = h.modelStatusToString(h.getModelStatus()).lower()
    r = dict(status="time_limit" if s == "time limit reached" else s, objective=i.objective_function_value, bound=i.mip_dual_bound, nodes=i.mip_node_count, time=t)
else:
    from enomoto_solver import benchmark_highs as bh
    m, _, _, _ = bh._read_our_model(Path(mps)); t = time.perf_counter(); q = m.solve(None, False, tl, gap, None, th); t = time.perf_counter() - t
    r = dict(status=q["status"], objective=q["objective"], bound=q["best_bound"], nodes=q["nodes"], time=t, first=q.get("first_solution_time"))
# inf・nan (1e29 以上も) は JSON に出さず null にし、どれだったかを別の欄 nonfinite に文字で残す (例 {"bound": "-inf"})。該当がなければ欄を付けない
kind = lambda v: None if not isinstance(v, float) or abs(v) < 1e29 else "nan" if v != v else "+inf" if v > 0 else "-inf"  # noqa: E731
bad = {k: kind(v) for k, v in r.items() if kind(v)}
print(json.dumps({**{k: None if k in bad else v for k, v in r.items()}, **({"nonfinite": bad} if bad else {})}))
