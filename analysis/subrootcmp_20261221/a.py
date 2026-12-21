"""subrootcmp の段 A: 根の sub-MIP を当方と HiGHS で並べる。  python3 a.py 問題 [問題 ...] → res_a_<SUBROOT_HOST>.jsonl (続きから。SUBROOT_SRC に入っているビルドの印)・logs/
問題ごとに:
 1. 当方 (印なしの既定、1T・種 1) を `ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_DIAG_SUBMIPDUMP` で、時間の上限 600 秒のまま回し、
    gapsplit の根の秒 + 30 秒で外から止める (根の発見法の枠は時間の上限で決まるので、上限は変えない)。ログ全体を logs/<問題>_ours.err.gz に残す。
 2. 根の sub-MIP (書き出しの secs が 木の始めの solve 以下) の書き出しを、最初から 12 本まで、4 通りで解く:
    - hsub: HiGHS を HiGHS の solveSubMip と同じ設定で (presolve on・mip_heuristic_effort 0.8・mip_max_nodes 200・mip_max_leaves 500・
      mip_max_stall_nodes 12・mip_pscost_minreliable 0・mip_detect_symmetry false・objective_bound = 当方の打ち切り値)、30 秒まで
    - hfull: HiGHS の既定 (objective_bound だけ同じ)、30 秒まで。固定の中にどれだけ良い解があるか
    - oout: 当方を外側の求解として (ENOMOTO_MIP_CUTOFF = 打ち切り値)、30 秒まで
    - osub: 当方を根の sub-MIP の形で (ENOMOTO_MIP_DEBUG_AS_SUBMIP=1、ノードと時間の上限は書き出しの記録のまま)。元の回の再現の確かめ
 3. HiGHS (元の問題、1T) を、根の発見法を 1 つずつ切って回す: norens (mip_heuristic_run_rens=false)・norrc (…_root_reduced_cost=false)、
    時間の上限 = 2 × gapsplit で HiGHS が最適値に届いた秒 + 30 (600 まで)。ログ全体を logs/<問題>_highs_<腕>.log.gz に。
書き出しの MPS は終わったら消す (場所は SUBROOT_DUMP、既定は /tmp/subrootcmp_dump)。"""
import gzip, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts")); sys.path.insert(0, str(WT / "analysis/gapsplit_20261221"))
import run_miplib_benchmark as rb  # noqa: E402
import parse  # noqa: E402
HOST = os.environ.get("SUBROOT_HOST", "?")
OUT = D / f"res_a_{HOST}.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
DUMP = Path(os.environ.get("SUBROOT_DUMP", "/tmp/subrootcmp_dump"))
SRC = os.environ.get("SUBROOT_SRC", "?")
done = {(r["problem"], r["what"], r.get("sub")) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
G = {e["problem"]: e for e in json.load(open(WT / "analysis/gapsplit_20261221/summ.json"))}
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"


def worker(solver, mps, tl, env, timeout):
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(mps), "--time-limit", str(tl), "--threads", "1"],
                            env=env, capture_output=True, text=True, timeout=timeout)
        out, err = pr.stdout, pr.stderr
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or ""); err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    return (res or {"status": "crash"}), out, err, time.time() - t0


def rec(p, what, res, **kw):
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "what": what, "host": HOST, "src": SRC, "result": res, **kw, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")


def highs_topt(log, opt):
    for l in log.splitlines():
        m = parse.ROW.match(l)
        if m and m[1]:
            try: v = float(m[7])
            except ValueError: continue
            if opt is not None and abs(v - opt) <= 1e-6 * max(1, abs(opt)): return float(m[13]), m[1], int(m[2])
    return None


def one(p):
    g = G[p]; opt = g["obj_h"]
    mps = rb.fetch(p, WT / ".miplib_cache")
    dd = DUMP / p
    if (p, "ours", None) not in done:
        shutil.rmtree(dd, ignore_errors=True); dd.mkdir(parents=True)
        # 時間の上限は 600 秒のまま (根の発見法の枠 ROOTCAP などが時間の上限で決まるので、gapsplit の回とそろえる)。根の終わり + 30 秒で外から止める
        tl = 600.0
        env = dict(env0, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_TRACE_INC="1", ENOMOTO_MIP_DIAG_SUBMIPDUMP=str(dd))
        res, out, err, w = worker("ours", mps, tl, env, min(g["root_o"] + 30.0, 700.0))
        with gzip.open(LOGS / f"{p}_ours.err.gz", "wt") as f: f.write(err)
        shutil.copy(dd / "sub.jsonl", LOGS / f"{p}_sub.jsonl") if (dd / "sub.jsonl").exists() else None
        rec(p, "ours", res, tl=tl, wall=round(w, 1))
    # 根の sub-MIP
    subs = [json.loads(l) for l in open(LOGS / f"{p}_sub.jsonl")] if (LOGS / f"{p}_sub.jsonl").exists() else []
    lines = gzip.open(LOGS / f"{p}_ours.err.gz", "rt").read().splitlines()
    trs = [l for l in lines if l.startswith("TRSTAT: tree start")]
    tstart = float(re.search(r"solve ([0-9.]+)", trs[-1])[1]) if trs else float("inf")
    sml = [l for l in lines if l.startswith("MIP:   sub-MIP:")]
    for k, s in enumerate(subs):
        s["log"] = sml[k][:300] if k < len(sml) and len(sml) == len(subs) else None
    root = [(k, s) for k, s in enumerate(subs) if s["secs"] <= tstart][:12]
    for k, s in root:
        f = Path(s["file"])
        if not f.exists(): continue
        pl = s["prune_limit"]
        base = dict(sub=k, secs=s["secs"], nint=s["nint"], nfix=s["nfix"], node_limit=s["node_limit"], time_limit=s["time_limit"], prune_limit=pl,
                    incumbent=s["incumbent"], our_status=s["status"], our_accepted=s["accepted"], our_secs=s["solve_secs"], log=s["log"])
        ob = [f"objective_bound={pl}"] if pl is not None else []
        if (p, "hsub", k) not in done:
            o = ",".join(["presolve=on", "mip_heuristic_effort=0.8", "mip_max_nodes=200", "mip_max_leaves=500", "mip_max_stall_nodes=12",
                          "mip_pscost_minreliable=0", "mip_detect_symmetry=false"] + ob)
            res, *_ , w = worker("highs", f, 30, dict(env0, ENOMOTO_BENCH_HIGHS_OPT=o), 200)
            rec(p, "hsub", res, **base)
        if (p, "hfull", k) not in done:
            res, *_ , w = worker("highs", f, 30, dict(env0, ENOMOTO_BENCH_HIGHS_OPT=",".join(ob)), 200)
            rec(p, "hfull", res, **base)
        if (p, "oout", k) not in done:
            e = dict(env0); e.update({"ENOMOTO_MIP_CUTOFF": str(pl)} if pl is not None else {})
            res, *_ , w = worker("ours", f, 30, e, 300)
            rec(p, "oout", res, **base)
        if (p, "osub", k) not in done:
            e = dict(env0, ENOMOTO_MIP_DEBUG_AS_SUBMIP="1", ENOMOTO_MIP_NODE_LIMIT=str(s["node_limit"])); e.update({"ENOMOTO_MIP_CUTOFF": str(pl)} if pl is not None else {})
            res, *_ , w = worker("ours", f, max(s["time_limit"] or 30, 0.1), e, 300)
            rec(p, "osub", res, **base)
    shutil.rmtree(dd, ignore_errors=True)
    # HiGHS の腕を 1 つずつ切る
    th = highs_topt(gzip.open(WT / f"analysis/gapsplit_20261221/logs/{p}_highs.log.gz", "rt").read(), opt)
    tl = min(600.0, 2 * (th[0] if th else 300) + 30)
    for arm, o in (("norens", "mip_heuristic_run_rens=false"), ("norrc", "mip_heuristic_run_root_reduced_cost=false")):
        if (p, "highs_" + arm, None) in done: continue
        res, out, err, w = worker("highs", mps, tl, dict(env0, ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT=o), tl + 400)
        with gzip.open(LOGS / f"{p}_highs_{arm}.log.gz", "wt") as f: f.write(out + "\n" + err)
        rec(p, "highs_" + arm, res, tl=tl, topt=highs_topt(out, opt), topt_def=th)


if __name__ == "__main__":
    MARK.write_text(f"pid {os.getpid()}\nwhat subrootcmp 段 A\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    try:
        for p in sys.argv[1:]:
            one(p); print(p, "done", flush=True)
    finally:
        try:
            if MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
        except OSError: pass
