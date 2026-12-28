"""HiGHS 1.16.1 (highspy) を 1 問ずつ回し、ログを hlogs/ に、結果を JSON 1 行で res に足す (下界の 3 問の比べ、2026-12-28)。
使い方: python3 hrun.py 結果.jsonl 秒 スレッド 問題 [問題 ...]  (問題は .miplib_cache/<名>.mps、続きから)
環境変数 HRUN_NORESTART=1 で mip_allow_restart=false (ログの名は hnr…、結果の行に norestart)"""
import json, os, sys, time
from pathlib import Path
import highspy
D = Path(__file__).resolve().parent; C = D.parents[1] / ".miplib_cache"
out, tl, th = Path(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
NR = os.environ.get("HRUN_NORESTART") == "1"
done = {(r["problem"], r["th"]) for r in map(json.loads, open(out))} if out.exists() else set()
for p in sys.argv[4:]:
    if (p, th) in done: continue
    h = highspy.Highs(); lg = D / "hlogs" / f"{'hnr' if NR else 'h'}{th}T_{p}.log"
    for k, v in [("output_flag", True), ("log_to_console", False), ("log_file", str(lg)), ("time_limit", tl), ("threads", th), ("mip_rel_gap", 1e-4)] + ([("mip_allow_restart", False)] if NR else []): h.setOptionValue(k, v)
    h.readModel(str(C / f"{p}.mps")); t = time.perf_counter(); h.run(); t = time.perf_counter() - t; i = h.getInfo()
    r = dict(problem=p, th=th, tl=tl, status=h.modelStatusToString(h.getModelStatus()), objective=i.objective_function_value, bound=i.mip_dual_bound, nodes=i.mip_node_count, time=round(t, 2), **({"norestart": True} if NR else {}))
    open(out, "a").write(json.dumps(r) + "\n"); print(r, flush=True)
