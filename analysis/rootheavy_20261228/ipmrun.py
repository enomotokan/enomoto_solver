"""(ipmprof_20261204/run.py の写し。置き場だけ違う) 書き出した根の LP (mps/<問題>.mps) を内点法 + クロスオーバーで解き、段ごとの時間を取る。1 回ずつ別のプロセスで回す。
使い方: python run.py 出力.jsonl 時間の上限 印... -- 問題...
  印: ours<T> (当方 lp_solver="ipm_crossover"、T スレッド)、ipx<T> (HiGHS 1.15.1 の IPX、run_crossover on)、hipo<T> (HiGHS の HiPO)。
  当方は ENOMOTO_DEBUG_IPM・ENOMOTO_DEBUG_CROSSOVER・ENOMOTO_IPM_PROF を立て、stderr を logs/<問題>_<印>.log に残す。
  HiGHS は presolve を既定 (on) のまま、ログを logs/<問題>_<印>.log に書く。環境変数 HIGHS_DEV=1 で log_dev_level=1 (IPX の kktiter などを出す)。
  出力の 1 行: 問題・印・状態・目的値・経過秒・最大メモリ (maxrss_mb、MPS の読み込みを含む)・(当方) 節目の時刻 (_core.last_solve_events)・(HiGHS) 反復の数。
済んだ (問題, 印) は飛ばす (2 時間の上限で止まったら同じコマンドで回し直す)。"""
import json, os, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
args = sys.argv[1:]
k = args.index("--")
out, tl, tags, probs = Path(args[0]), float(args[1]), args[2:k], args[k + 1:]
(HERE / "logs").mkdir(exist_ok=True)
# 環境変数 SUF: ログの名前と記録に付ける接尾辞 (同じ印で設定を変えた回。環境変数はそのまま子に渡る)
SUF = os.environ.get("SUF", "")
done = set()
if out.exists():
    for l in out.read_text().splitlines():
        r = json.loads(l); done.add((r["problem"], r["tag"], r.get("suffix", "")))

OURS = r'''
import json, sys, time
import enomoto_solver as e
from enomoto_solver import _core
M = e.Model(); M.readModel(sys.argv[1])
t0 = time.time()
s = M.solve(lp_solver="ipm_crossover", threads=int(sys.argv[2]), time_limit=float(sys.argv[3]))
t = time.time() - t0
import resource
print("RESULT " + json.dumps({"status": s.status, "obj": s.objective, "t": round(t, 3), "maxrss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024), "events": _core.last_solve_events()}), flush=True)
'''

HIGHS = r'''
import json, sys, time
import highspy
h = highspy.Highs()
h.setOptionValue("output_flag", True); h.setOptionValue("log_to_console", False); h.setOptionValue("log_file", sys.argv[4])
h.setOptionValue("solver", sys.argv[5]); h.setOptionValue("run_crossover", "on")
h.setOptionValue("threads", int(sys.argv[2])); h.setOptionValue("time_limit", float(sys.argv[3]))
import os
if os.environ.get("HIGHS_DEV"):
    h.setOptionValue("log_dev_level", int(os.environ["HIGHS_DEV"]))  # 1: IPX の反復ごとの共役残差法の回数 (kktiter) と基底の入れ替え (pivots)
    h.setOptionValue("log_to_console", True)  # IPX の Debug は画面への出力にだけ出る (run.py が logs/<問題>_<印>.console に残す)
h.readModel(sys.argv[1])
t0 = time.time(); h.run(); t = time.time() - t0
i = h.getInfo()
import resource
print("RESULT " + json.dumps({"maxrss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024), "status": h.modelStatusToString(h.getModelStatus()), "obj": i.objective_function_value, "t": round(t, 3),
      "ipm_iters": i.ipm_iteration_count, "xo_iters": i.crossover_iteration_count, "simplex_iters": i.simplex_iteration_count}), flush=True)
'''

for p in probs:
    mps = HERE / "mps" / f"{p}.mps"
    if not mps.exists():
        print(p, "no mps"); continue
    for tag in tags:
        if (p, tag, SUF) in done:
            continue
        kind, th = tag.rstrip("0123456789"), tag[len(tag.rstrip("0123456789")):]
        log = HERE / "logs" / f"{p}_{tag}{SUF}.log"
        if kind == "ours":
            env = dict(os.environ, ENOMOTO_DEBUG_IPM="1", ENOMOTO_DEBUG_CROSSOVER="1", ENOMOTO_IPM_PROF="1")
            cmd = [sys.executable, "-c", OURS, str(mps), th, str(tl)]
        else:
            env = dict(os.environ)
            cmd = [sys.executable, "-I", "-c", HIGHS, str(mps), th, str(tl), str(log), {"ipx": "ipm", "hipo": "hipo"}[kind]]
        t0 = time.time()
        try:
            r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=tl + 900)
            so, se = r.stdout, r.stderr
        except subprocess.TimeoutExpired as ex:
            so, se = "", "TIMEOUT"
        if kind == "ours":
            log.write_text(se)
        elif os.environ.get("HIGHS_DEV"):
            log.with_suffix(".console").write_text(so)
        rec = {"problem": p, "tag": tag, "wall": round(time.time() - t0, 2)}
        if SUF:
            rec["suffix"] = SUF
        res = [l for l in so.splitlines() if l.startswith("RESULT ")]
        if res:
            rec.update(json.loads(res[-1][7:]))
        else:
            rec["error"] = (se.strip().splitlines() or ["?"])[-1][:300]
        with out.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        print(json.dumps({k2: v for k2, v in rec.items() if k2 != "events"}), flush=True)
