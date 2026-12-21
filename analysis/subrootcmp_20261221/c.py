"""subrootcmp の段 C: HiGHS の sub-MIP の中で何が効くか。  python3 c.py 問題 [問題 ...] → res_c.jsonl
段 A と同じく当方を (時間の上限 600 秒、根の終わり + 30 秒で止めて) 回して根の sub-MIP を書き出す (書き出しは logs/ に残さない)。
段 A で「呼んだ時点で当方が最適値を持たず、HiGHS の solveSubMip の設定 (hsub) なら最適値を出した」sub-MIP を、hsub の設定から 1 つずつ変えて解く:
  base (hsub のまま)・eff005 (mip_heuristic_effort=0.05、HiGHS の外側の既定)・eff0 (0)・nopre (presolve=off)・norens・norins・norrc
  (mip_heuristic_run_rens / _rins / _root_reduced_cost = false)・nofp (mip_heuristic_run_feasibility_jump? ではなく
  mip_heuristic_run_zi_round・shifting は既定で切なので見ない)。各 30 秒まで。"""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(D))
import a  # noqa: E402  (worker・G・env0 を使う。a の __main__ は走らない)
OUT = D / "res_c.jsonl"
BASE = ["presolve=on", "mip_heuristic_effort=0.8", "mip_max_nodes=200", "mip_max_leaves=500", "mip_max_stall_nodes=12",
        "mip_pscost_minreliable=0", "mip_detect_symmetry=false"]
VAR = {"base": [], "eff005": ["mip_heuristic_effort=0.05"], "eff0": ["mip_heuristic_effort=0"], "nopre": ["presolve=off"],
       "norens": ["mip_heuristic_run_rens=false"], "norins": ["mip_heuristic_run_rins=false"], "norrc": ["mip_heuristic_run_root_reduced_cost=false"],
       "nodes1e4": ["mip_max_nodes=10000", "mip_max_leaves=10000", "mip_max_stall_nodes=10000"]}


def opts(extra, pl):
    d = {}
    for kv in BASE + extra + ([f"objective_bound={pl}"] if pl is not None else []):
        k, v = kv.split("=", 1); d[k] = v
    return ",".join(f"{k}={v}" for k, v in d.items())


def targets(p):
    """段 A の結果から、当方が最適値を持たない時点の sub-MIP で hsub が最適値を出した番号"""
    opt = a.G[p]["obj_h"]; ok = lambda x: x is not None and abs(x - opt) <= 1e-6 * max(1, abs(opt))
    t = set()
    for f in D.glob("res_a_*.jsonl"):
        for l in open(f):
            r = json.loads(l)
            if r["problem"] == p and r["what"] == "hsub" and not ok(r.get("incumbent")) and ok(r["result"].get("objective")): t.add(r["sub"])
    return sorted(t)


def one(p):
    ts = targets(p)
    if not ts: print(p, "対象なし"); return
    mps = a.rb.fetch(p, WT / ".miplib_cache")
    dd = a.DUMP / ("c_" + p); shutil.rmtree(dd, ignore_errors=True); dd.mkdir(parents=True)
    env = dict(a.env0, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DIAG_SUBMIPDUMP=str(dd))
    a.worker("ours", mps, 600.0, env, min(a.G[p]["root_o"] + 30.0, 700.0))
    subs = [json.loads(l) for l in open(dd / "sub.jsonl")]
    for k in ts:
        if k >= len(subs): continue
        s = subs[k]
        for name, ex in VAR.items():
            res, *_, w = a.worker("highs", s["file"], 30, dict(a.env0, ENOMOTO_BENCH_HIGHS_OPT=opts(ex, s["prune_limit"])), 200)
            with open(OUT, "a") as f:
                f.write(json.dumps({"problem": p, "sub": k, "var": name, "nfix": s["nfix"], "nint": s["nint"], "incumbent": s["incumbent"],
                                    "prune_limit": s["prune_limit"], "result": res, "host": a.HOST, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
            print(p, k, name, res.get("status"), res.get("objective"), res.get("nodes"), round(res.get("time") or 0, 2), flush=True)
    shutil.rmtree(dd, ignore_errors=True)


if __name__ == "__main__":
    a.MARK.write_text(f"pid {os.getpid()}\nwhat subrootcmp 段 C\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    try:
        for p in sys.argv[1:]: one(p)
    finally:
        try:
            if a.MARK.read_text().startswith(f"pid {os.getpid()}\n"): a.MARK.unlink()
        except OSError: pass
