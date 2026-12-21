"""roottime: 根の時間の内訳を取るためのログを集める。  python3 r.py 問題 [問題 ...] → res_r.jsonl・logs/
当方: 印なしの既定、1T・種 1、時間の上限 600 秒 (gapsplit とそろえる。根の枠は時間の上限で決まる)、`ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_DEBUG_PRETIME=1`・`_FINE=1` (前処理の段ごとの秒の表 `PRETIME`) のログ全体を
  logs/<問題>_ours.err.gz に。gapsplit の根の秒 + 15 秒で外から止める (根の内訳だけが要る)。
HiGHS 1.16.1: 1T、`log_dev_level=1`・`presolve_rule_logging=true` (前処理の規則ごとの数・列挙の前処理の行が出る)、
  ログ全体を logs/<問題>_highs.log.gz に。gapsplit の HiGHS の根の秒 + 15 秒で止める (解き終わればそこまで)。"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = D / "res_r.jsonl"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
G = {e["problem"]: e for e in json.load(open(WT / "analysis/gapsplit_20261221/summ.json"))}
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
HOST = os.environ.get("ROOTTIME_HOST", "?"); SRC = os.environ.get("ROOTTIME_SRC", "?")
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"
done = {(r["problem"], r["solver"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()


def run(p, solver):
    g = G[p]; mps = rb.fetch(p, WT / ".miplib_cache")
    if solver == "ours":
        env = dict(env0, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="1", ENOMOTO_MIP_DEBUG_PRETIME_FINE="1"); cap = min(g["root_o"], 600.0) + 15.0
    else:
        env = dict(env0, ENOMOTO_BENCH_HIGHS_LOG="1", ENOMOTO_BENCH_HIGHS_OPT="log_dev_level=1,presolve_rule_logging=true"); cap = min(g["root_h"], 600.0) + 15.0
    t0 = time.time()
    try:
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), f"--worker-{solver}", str(mps), "--time-limit", "600", "--threads", "1"],
                            env=env, capture_output=True, text=True, timeout=cap)
        out, err = pr.stdout, pr.stderr; stopped = False
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or ""); err = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or ""); stopped = True
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    with gzip.open(LOGS / f"{p}_{solver}.log.gz", "wt") as f: f.write(err if solver == "ours" else out + "\n" + err)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "solver": solver, "stopped": stopped, "cap": cap, "result": res, "wall": round(time.time() - t0, 1),
                            "host": HOST, "src": SRC, "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
    print(p, solver, "stopped" if stopped else (res or {}).get("status"), round(time.time() - t0, 1), flush=True)


if __name__ == "__main__":
    MARK.write_text(f"pid {os.getpid()}\nwhat roottime\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    try:
        for p in sys.argv[1:]:
            for s in ("ours", "highs"):
                if (p, s) not in done: run(p, s)
    finally:
        try:
            if MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
        except OSError: pass
