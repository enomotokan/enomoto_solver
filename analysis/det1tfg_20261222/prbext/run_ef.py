"""PRBEXT2 (3+4 = e・f と b) の確かめ (README 9.4 節)。リポジトリの根で: EF_STAGE=1|2 [EF_NEW=ef|efb] OPENBLAS_NUM_THREADS=1 python3 analysis/det1tfg_20261222/prbext/run_ef.py
腕: def (既定)・ef / efb (ENOMOTO_MIP_PRBEXT2)・p0 (ENOMOTO_MIP_PRBEXT=0)。1T。ログ (ENOMOTO_MIP_LOG=1) から前処理の終わり
(最初の `SHRINK presolve end: restart 0, t ..s`) と根の LP の時刻を拾う。止めても同じコマンドで続きから回る。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
OUT = D / os.environ.get("EF_OUT", "res_ef.jsonl")
ARMS = {"def": {}, "ef": {"ENOMOTO_MIP_PRBEXT2": "ef"}, "efb": {"ENOMOTO_MIP_PRBEXT2": "efb"}, "efg": {"ENOMOTO_MIP_PRBEXT2": "efg"}, "p0": {"ENOMOTO_MIP_PRBEXT": "0"}}
NEW = os.environ.get("EF_NEW", "efb")
STAGE = os.environ.get("EF_STAGE", "1")
if STAGE == "1":
    # b を残すかを ns1760995 種 1 で決める
    JOBS = [("ns1760995", 1, 600, a) for a in ("ef", "efb")]
elif STAGE == "4":
    # 同じ台で p0 と並べる (README 13 節): 台が遅くなったので、efg で根の LP が終わらなかった 2 問を p0 でも回す
    JOBS = [(p, 1, 600, "p0") for p in ["neos-5273874-yomtsa", "triptim7"]]
elif STAGE == "3":
    # g の確かめ (README 13 節): efg を種 1 で
    JOBS = [(p, 1, 600, "efg") for p in ["neos-5273874-yomtsa", "ex9", "ex10", "mzzv42z", "nursesched-sprint02", "air05", "neos-578379", "triptim7", "ns1760995"]]
else:
    PS = ["ex9", "ex10", "mzzv42z", "nursesched-sprint02", "air05", "neos-860300"]
    JOBS = [(p, s, 600, a) for s in (1, 2, 3) for p in PS for a in ("def", NEW, "p0")]
    JOBS += [("ns1760995", s, 600, a) for s in (1, 2, 3) for a in ("def", NEW, "p0")]
    JOBS += [("ns1760995", 1, 3600, a) for a in (NEW, "p0")]
done = set()
if OUT.exists():
    for l in open(OUT):
        d = json.loads(l); done.add((d["problem"], d["seed"], d["tl"], d["arm"]))
M = WT / ".git/measuring"
M.write_text(f"pid {os.getpid()}\nwhat prbext2 ef\n")
try:
    for p, s, tl, a in JOBS:
        if (p, s, tl, a) in done:
            continue
        mps = next((WT / ".miplib_cache").glob(p + ".mps*"))
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ARMS[a]); env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(s), "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_MIP_LOG": "1"})
        t0 = time.time()
        try:
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(tl), "--threads", "1"],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=tl + 600)
            res = json.loads(pr.stdout.strip().splitlines()[-1]); err = pr.stderr
        except Exception as e:
            res = {"status": "crash", "msg": str(e)[:200]}; err = ""
        if p in ("ns1760995", "neos-5273874-yomtsa", "neos-578379", "triptim7") and err:
            (D / "logs").mkdir(exist_ok=True)
            with gzip.open(D / "logs" / f"{p}_s{s}_t{tl}_{a}.log.gz", "wt") as f:
                f.write(err)
        m = re.search(r"SHRINK presolve end: restart 0, t ([0-9.]+)s", err)
        lp = re.search(r"MIP: solving the root LP \(([0-9.]+)s\)", err)
        prb = [l[:300] for l in err.splitlines() if "PRELCG P pass" in l or "PRBENUM b:" in l][-6:]
        row = {"problem": p, "seed": s, "tl": tl, "arm": a, "result": res, "pre": float(m[1]) if m else None, "lp_in": float(lp[1]) if lp else None, "prb": prb, "wall": round(time.time() - t0, 1)}
        with open(OUT, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(p, s, tl, a, res.get("status"), res.get("nodes"), round(res.get("time", 0), 1), "pre", row["pre"], "lp_in", row["lp_in"], flush=True)
finally:
    M.unlink(missing_ok=True)
print("all-done")
