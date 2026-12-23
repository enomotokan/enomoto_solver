"""PRBEXT2=ef の仕上げ (HEAD5 の手配、HJZ2 の作業表、Gzxc の台)。HJZ2 の版 (0c634b81b + src の差分 = 後の d1e8e4149) の作業木で:
OPENBLAS_NUM_THREADS=1 python3 analysis/det1tfg_20261222/prbext/run_ef_Gzxc.py
腕: def (既定)・ef (ENOMOTO_MIP_PRBEXT2=ef)・p0 (ENOMOTO_MIP_PRBEXT=0)。1T、600 秒、種 1〜3、同じ (問題, 種) の 3 腕は続けて。
行の形は run_ab.py と同じ (pre・lp_in・prb)。prb には PRBEXT の延長のログの行も拾う。止めても同じコマンドで続きから回る。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
MAIN = Path("/home/user/enomoto_solver")
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
OUT = D / "res_ef_Gzxc.jsonl"
LOG = D / "logs_ef_Gzxc"; LOG.mkdir(exist_ok=True)
ARMS = {"def": {}, "ef": {"ENOMOTO_MIP_PRBEXT2": "ef"}, "p0": {"ENOMOTO_MIP_PRBEXT": "0"}}
PROBS = ["neos-578379", "neos-5273874-yomtsa", "neos-738098"]
ORD = [("def", "ef", "p0"), ("ef", "p0", "def"), ("p0", "def", "ef")]
# HJZ2 の指定: 先に種 1・2 を 3 問、時間があれば種 3
JOBS = [(p, s, 600, a) for ss in ((1, 2), (3,)) for i, p in enumerate(PROBS) for s in ss for a in ORD[(i + s) % 3]]
done = set()
if OUT.exists():
    for l in open(OUT):
        d = json.loads(l); done.add((d["problem"], d["seed"], d["tl"], d["arm"]))
src = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip() + "+ef.patch"
M = MAIN / ".git/measuring"
M.write_text(f"pid {os.getpid()}\nwhat Gzxc prbext2 ef ({WT})\n")
try:
    for p, s, tl, a in JOBS:
        if (p, s, tl, a) in done:
            continue
        mps = rb.fetch(p, MAIN / ".miplib_cache")
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ARMS[a]); env.update({"PYTHONPATH": str(WT / "python"), "ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(s), "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1"})
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                                cwd="/", env=env, capture_output=True, text=True, timeout=tl + 600)
            res = json.loads(pr.stdout.strip().splitlines()[-1]); err = pr.stderr
        except Exception as e:
            res = {"status": "crash", "msg": str(e)[:200]}; err = ""
        res.pop("x", None); res.pop("trace", None)
        with gzip.open(LOG / f"{p}_s{s}_t{tl}_{a}.log.gz", "wt") as f:
            f.write(err)
        m = re.search(r"SHRINK presolve end: restart 0, t ([0-9.]+)s", err)
        lp = re.search(r"MIP: solving the root LP \(([0-9.]+)s\)", err)
        prb = [l[:300] for l in err.splitlines() if "PRELCG P pass" in l or "PRBENUM b:" in l or "PRBEXT:" in l][-8:]
        row = {"problem": p, "seed": s, "tl": tl, "arm": a, "src": src, "result": res, "pre": float(m[1]) if m else None, "lp_in": float(lp[1]) if lp else None, "prb": prb, "wall": round(time.time() - t0, 1)}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, s, tl, a, res.get("status"), res.get("nodes"), round(res.get("time", 0), 1), res.get("objective"), "pre", row["pre"], "lp_in", row["lp_in"], flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"):
        M.unlink()
print("all-done")
