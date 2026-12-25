"""2 つの版の 1T の道筋が同じかの確かめ: python3 pathsame.py <前の版の作業木> <後の版の作業木> <出力.jsonl> [--tl 120] [--jobs 4] [--probs P58|a,b]
同じ問題 (種 1、既定) を両方の版で解き、両方とも解き終えた問題で状態・目的値・ノード数・根の下界・LP の反復が一致するかを見る。
時間切れの問題は道筋が時計で変わるので、ログの暫定解の値の並びの共通部分だけを見る (秒は比べない)。計測中の印は置かない (秒の比べには使わない)。"""
import argparse, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]
a = argparse.ArgumentParser(); a.add_argument("old"); a.add_argument("new"); a.add_argument("out"); a.add_argument("--tl", type=int, default=120); a.add_argument("--jobs", type=int, default=4); a.add_argument("--probs", default="P58"); A = a.parse_args()
V = {"old": Path(A.old).resolve(), "new": Path(A.new).resolve()}
sys.path.insert(0, str(V["new"] / "scripts")); sys.path.insert(0, str(MAIN / "analysis/cbcimpl_20261029"))
import run_miplib_benchmark as rb, probs  # noqa: E402
PR = list(probs.PROBS) if A.probs == "P58" else A.probs.split(",")
K = ("status", "objective", "bound", "nodes", "root_bound", "root_lp_value")
def one(j):
    p, v = j; env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(PYTHONPATH=str(V[v] / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1")
    r = subprocess.run([sys.executable, str(V[v] / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(rb.fetch(p, MAIN / ".miplib_cache")), "--time-limit", str(A.tl), "--threads", "1"], cwd="/", env=env, capture_output=True, text=True, errors="replace")
    js = [l for l in r.stdout.splitlines() if l.startswith("{")]; x = json.loads(js[-1]) if js else {"status": "crash"}
    it = [l.split("lp_iters ")[1].split()[0] for l in r.stderr.splitlines() if l.startswith("MIP:") and " lp_iters " in l]
    d = {k: x.get(k) for k in K}; d["time"] = x.get("time"); d["last_lp_iters"] = it[-1] if it else None
    d["inc"] = [l.split()[2] for l in r.stderr.splitlines() if l.startswith("MIP-INC ")]
    return d
J = [(p, v) for p in PR for v in V]
for p in PR: rb.fetch(p, MAIN / ".miplib_cache")
same = bad = lim = 0
with ThreadPoolExecutor(A.jobs) as ex, open(A.out, "w") as f:
    R = dict(zip(J, ex.map(one, J)))
    for p in PR:
        o, n = R[p, "old"], R[p, "new"]
        if o["status"] == n["status"] and o["status"] in ("optimal", "infeasible"):
            ok = all(o[k] == n[k] for k in (*K, "inc", "last_lp_iters") if k != "time")
            tag = "same" if ok else "DIFF"; same += ok; bad += not ok
        else:
            m = min(len(o["inc"]), len(n["inc"])); ok = o["inc"][:m] == n["inc"][:m]
            tag = "limit-prefix-same" if ok else "limit-prefix-diff"; lim += 1
        f.write(json.dumps(dict(p=p, tag=tag, old=o, new=n)) + "\n")
        if tag != "same": print(p, tag, {k: (o[k], n[k]) for k in K}, len(o["inc"]), len(n["inc"]))
print(f"一致 {same}、不一致 {bad}、時間切れを含む {lim}、全 {len(PR)}")
