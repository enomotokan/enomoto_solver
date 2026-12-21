"""試作 ENOMOTO_MIP_SUBROOT の確かめの段 1: H7if の subrootcmp (analysis/subrootcmp_20261221/a.py) と同じ書き出しの根の sub-MIP を、
当方の根の sub-MIP の形 (`ENOMOTO_MIP_DEBUG_AS_SUBMIP=1`、ノードと時間の上限・打ち切り値は書き出しの記録のまま) で、腕 def・r・rl の 3 通りに解く。
使い方 (リポジトリの根から): python3 analysis/subroot_20261221/sub.py 問題 [問題 ...] → res_sub_<SUBROOT_HOST>.jsonl (続きから)
- 書き出しは既定 (印なし) の回 (1T・種 1・時間の上限 600 秒、gapsplit の根の秒 + 30 秒で外から止める) で取るので、固定は subrootcmp と同じ。
- 最適値は gapsplit の HiGHS の値。subrootcmp の hsub (HiGHS の solveSubMip の設定) の結果は res_a_*.jsonl にある。
- 書き出しの MPS は終わったら消す (場所は SUBROOT_DUMP、既定は /tmp/subroot_dump)。"""
import gzip, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
HOST = os.environ.get("SUBROOT_HOST", "?")
OUT = D / f"res_sub_{HOST}.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
DUMP = Path(os.environ.get("SUBROOT_DUMP", "/tmp/subroot_dump"))
done = {(r["problem"], r["what"], r.get("sub")) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
G = {e["problem"]: e for e in json.load(open(WT / "analysis/gapsplit_20261221/summ.json"))}
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
ARMS = {"def": {}, "r": {"ENOMOTO_MIP_SUBROOT": "r"}, "rl": {"ENOMOTO_MIP_SUBROOT": "rl"}}


def worker(mps, tl, env, timeout):
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                            env=env, capture_output=True, text=True, timeout=timeout)
        out, err = pr.stdout, pr.stderr
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or ""); err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    return (res or {"status": "crash"}), err, time.time() - t0


def rec(p, what, res, **kw):
    res = {k: v for k, v in res.items() if k not in ("x", "trace")}
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "what": what, "host": HOST, "commit": commit, "result": res, **kw, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")


def one(p):
    g = G[p]; opt = g["obj_h"]
    mps = rb.fetch(p, WT / ".miplib_cache")
    dd = DUMP / p
    if (p, "ours", None) not in done or not (dd / "sub.jsonl").exists():
        shutil.rmtree(dd, ignore_errors=True); dd.mkdir(parents=True)
        env = dict(env0, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DIAG_SUBMIPDUMP=str(dd))
        res, err, w = worker(mps, 600.0, env, min(g["root_o"] + 30.0, 700.0))
        with gzip.open(LOGS / f"{p}_dump.err.gz", "wt") as f: f.write(err)
        if (p, "ours", None) not in done:
            rec(p, "ours", res, wall=round(w, 1))
    subs = [json.loads(l) for l in open(dd / "sub.jsonl")] if (dd / "sub.jsonl").exists() else []
    lines = gzip.open(LOGS / f"{p}_dump.err.gz", "rt").read().splitlines()
    trs = [l for l in lines if l.startswith("TRSTAT: tree start")]
    tstart = float(re.search(r"solve ([0-9.]+)", trs[-1])[1]) if trs else float("inf")
    root = [(k, s) for k, s in enumerate(subs) if s["secs"] <= tstart][:12]
    for k, s in root:
        f = Path(s["file"])
        if not f.exists(): continue
        pl = s["prune_limit"]
        base = dict(sub=k, secs=s["secs"], nint=s["nint"], nfix=s["nfix"], node_limit=s["node_limit"], time_limit=s["time_limit"], prune_limit=pl,
                    incumbent=s["incumbent"], our_status=s["status"], opt=opt)
        for a, extra in ARMS.items():
            if (p, "osub_" + a, k) in done: continue
            e = dict(env0, ENOMOTO_MIP_DEBUG_AS_SUBMIP="1", ENOMOTO_MIP_NODE_LIMIT=str(s["node_limit"]), **extra)
            e.update({"ENOMOTO_MIP_CUTOFF": str(pl)} if pl is not None else {})
            res, _, w = worker(f, max(s["time_limit"] or 30, 0.1), e, 300)
            rec(p, "osub_" + a, res, wall=round(w, 1), **base)
    shutil.rmtree(dd, ignore_errors=True)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        one(p); print(p, "done", flush=True)
