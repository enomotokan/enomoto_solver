"""prepass1: 前処理の 1 巡目と対称性の検出の手間を調べる (2026-12-22、HEAD5 経由の利用者の依頼)。
  python3 p.py 腕 問題 [--spy] [--cap 秒] → res_p.jsonl・logs/<問題>_<腕>.log.gz (と --spy なら logs/<問題>_<腕>.spy.txt)
1T・種 1・時間の上限 600 秒。腕は ARMS (base は試作の前の版、ほかは今の作業木の版)。`ENOMOTO_MIP_LOG=1`・`ENOMOTO_MIP_DEBUG_PRETIME=1`・`_FINE=1`。
--spy は py-spy --native で 100 Hz の抜き取りを取る (raw 形式、関数ごとの自分の数・含む数は spy.py で数える)。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOGS = D / "logs"; OUT = D / "res_p.jsonl"
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0["OPENBLAS_NUM_THREADS"] = "1"
BASE = {"PYTHONPATH": "/home/user/es_base/python"}  # 試作の前の版の作業木 (7.1 節は 43878d30e、7.6 節は先端に合わせた後の試作を除いた版)。腕の名前が base で始まるもの
L, N, X = {"ENOMOTO_MIP_ENUMLEAF": "1"}, {"ENOMOTO_MIP_REPRBNBR": "1"}, {"ENOMOTO_MIP_PRBEXT": "1"}
ARMS = {"def": {}, "prbext": X, "base": BASE, "base_px": {**BASE, **X},
        "leaf": L, "nbr": N, "all": {**L, **N}, "px_leaf": {**X, **L}, "px_nbr": {**X, **N}, "px_all": {**X, **L, **N}}
GITDIR = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip())
MARK = GITDIR / "measuring"


def run(arm, p, spy, cap):
    mps = rb.fetch(p, WT / ".miplib_cache")
    env = dict(env0, ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_PRETIME="1", ENOMOTO_MIP_DEBUG_PRETIME_FINE="1", **ARMS[arm])
    cmd = [sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", "600", "--threads", "1"]
    tag = f"{p}_{arm}" + ("_spy" if spy else "")
    if spy:
        cmd = ["py-spy", "record", "--native", "-r", "100", "-f", "raw", "-o", str(LOGS / f"{tag}.raw"), "--"] + cmd
    t0 = time.time()
    try:
        pr = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=cap)
        out, err, stopped = pr.stdout, pr.stderr, False
    except subprocess.TimeoutExpired as e:
        dec = lambda s: s.decode() if isinstance(s, bytes) else (s or "")
        out, err, stopped = dec(e.stdout), dec(e.stderr), True
    res = None
    for l in reversed(out.strip().splitlines()):
        if l.startswith("{"):
            try: res = json.loads(l); break
            except Exception: pass
    with gzip.open(LOGS / f"{tag}.log.gz", "wt") as f: f.write(err)
    pt = re.search(r"^PRETIME total=([0-9.]+)", err, re.M)
    with open(OUT, "a") as f:
        f.write(json.dumps({"problem": p, "arm": arm, "spy": spy, "stopped": stopped, "status": (res or {}).get("status"), "time": (res or {}).get("time"), "nodes": (res or {}).get("nodes"), "objective": (res or {}).get("objective"),
                            "presolve": float(pt[1]) if pt else None, "wall": round(time.time() - t0, 1),
                            "src": subprocess.run(["git", "-C", "/home/user/es_base", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() if arm.startswith("base") else subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() + "+wip",
                            "at": time.strftime("%m-%d %H:%M:%S")}, ensure_ascii=False) + "\n")
    print(tag, "stopped" if stopped else (res or {}).get("status"), (res or {}).get("time"), "presolve", pt[1] if pt else None, flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]; spy = "--spy" in a; a = [x for x in a if x != "--spy"]
    cap = 660.0
    if "--cap" in a: i = a.index("--cap"); cap = float(a[i + 1]); del a[i:i + 2]
    MARK.write_text(f"pid {os.getpid()}\nwhat prepass1\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    try:
        for p in a[1:]: run(a[0], p, spy, cap)
    finally:
        try:
            if MARK.read_text().startswith(f"pid {os.getpid()}\n"): MARK.unlink()
        except OSError: pass
