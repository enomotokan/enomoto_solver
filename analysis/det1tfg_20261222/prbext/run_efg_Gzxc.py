"""PRBEXT2=efg の追加 (HJZ2 の作業表、HEAD5 の手配、Gzxc の台)。0ac84d078 以降の作業木で:
OPENBLAS_NUM_THREADS=1 python3 analysis/det1tfg_20261222/prbext/run_efg_Gzxc.py
1. res_ef_Gzxc.jsonl に efg (ENOMOTO_MIP_PRBEXT2=efg) を追記: neos-578379・neos-738098 は種 1〜3 の 600 秒、
   neos-5273874-yomtsa は前処理を抜けるかを見るだけなので種 1〜3 の 120 秒
2. res_pre5_Gzxc.jsonl: 洗い出しの候補 5 問 × def・efg・p0、120 秒、種 1。同じ問題の 3 腕は続けて
1T、ENOMOTO_MIP_LOG=1。行の形は run_ef_Gzxc.py と同じ。加えて PRBEXT の延長の行の数・first P の真偽、
PRELCG P pass の秒の合計、根の LP に入ったかを拾う。止めても同じコマンドで続きから回る。"""
import gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[2]
MAIN = Path("/home/user/enomoto_solver")
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402
LOG = D / "logs_ef_Gzxc"; LOG.mkdir(exist_ok=True)
ARMS = {"def": {}, "def2": {}, "efg": {"ENOMOTO_MIP_PRBEXT2": "efg"}, "p0": {"ENOMOTO_MIP_PRBEXT": "0"}}
ORD = [("def", "efg", "p0"), ("efg", "p0", "def"), ("p0", "def", "efg")]
JOBS = [("res_ef_Gzxc.jsonl", p, s, 120 if p == "neos-5273874-yomtsa" else 600, "efg")
        for p in ["neos-5273874-yomtsa", "neos-578379", "neos-738098"] for s in (1, 2, 3)]
# HEAD5 の手配で、候補 5 問のうち aorere の後の 4 問 (reblock420・neos-4260495-otere・opm2-z12-s8・neos-4408804-prosna) は Ei45 に渡した
PRE5 = ["neos-4724674-aorere"]
# HEAD5 の頼みで def を efg と同じ版にそろえる: 腕 def2 (既定、この作業木の版) を 3 問 × 種 1〜3 で足す (efg と同じ時間)。
# res_ef_Gzxc.jsonl の def は 0c634b81b + 差分の版
JOBS += [("res_ef_Gzxc.jsonl", p, s, 120 if p == "neos-5273874-yomtsa" else 600, "def2")
         for p in ["neos-5273874-yomtsa", "neos-578379", "neos-738098"] for s in (1, 2, 3)]
JOBS += [("res_pre5_Gzxc.jsonl", p, 1, 120, a) for i, p in enumerate(PRE5) for a in ORD[i % 3]]
# HEAD5 の追加 (12-23 05:18): 738098 は種 4〜6 を def2・efg で (600 秒)。aorere の 300 秒は efg が下界・暫定解とも def より良いと分かったので取りやめ
JOBS += [("res_ef_Gzxc.jsonl", "neos-738098", s, 600, a) for s in (4, 5, 6) for a in (("efg", "def2") if s % 2 else ("def2", "efg"))]
done = set()
for fn in {j[0] for j in JOBS}:
    if (D / fn).exists():
        for l in open(D / fn):
            d = json.loads(l); done.add((fn, d["problem"], d["seed"], d["tl"], d["arm"]))
src = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
M = MAIN / ".git/measuring"
M.write_text(f"pid {os.getpid()}\nwhat Gzxc prbext2 efg ({WT})\n")
try:
    for fn, p, s, tl, a in JOBS:
        if (fn, p, s, tl, a) in done:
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
        ext = [l for l in err.splitlines() if "MIP: PRBEXT:" in l and "runs past the base cap" in l]
        psec = [float(x) for x in re.findall(r"PRELCG P pass \d+: probed \d+ of \d+ \(([0-9.]+)s", err)]
        row = {"problem": p, "seed": s, "tl": tl, "arm": a, "src": src, "result": res, "pre": float(m[1]) if m else None, "lp_in": float(lp[1]) if lp else None, "prb": prb,
               "ext_n": len(ext), "ext_first_p": [x.rsplit("first P ", 1)[1].rstrip(")") for x in ext if "first P " in x], "p_secs": round(sum(psec), 3), "p_passes": len(psec),
               "wall": round(time.time() - t0, 1)}
        with open(D / fn, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(fn, p, s, tl, a, res.get("status"), res.get("nodes"), round(res.get("time", 0), 1), res.get("objective"), "pre", row["pre"], "lp_in", row["lp_in"], "ext", row["ext_n"], "P", row["p_secs"], flush=True)
finally:
    if M.exists() and M.read_text().startswith(f"pid {os.getpid()}\n"):
        M.unlink()
print("all-done")
