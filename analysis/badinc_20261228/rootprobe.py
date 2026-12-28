#!/usr/bin/env python3
"""根の解探しが終わった所 (RHSTAT main RINS の行) で止め、その時の暫定解を見る。1T・時間の上限 600 秒 (手間の割合の決め方を本番と同じにする)。
python3 rootprobe.py res.jsonl 腕,腕,… 種,種,… 問題 …  (腕 def は札なし)。ログは logs/rp_<腕>_<問題>_s<種>.log.gz"""
import gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; MAIN = D.parents[1]; WT = MAIN.parent / "es_bi"
out, arms, seeds, probs = sys.argv[1], sys.argv[2].split(","), sys.argv[3].split(","), sys.argv[4:]
M = MAIN / ".git/measuring"; M.write_text(f"pid {os.getpid()}\n")
e0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
e0.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_RHSTAT="1")
for i, p in enumerate(probs):
    for s in seeds:
        for a in (arms if (i + int(s)) % 2 else arms[::-1]):
            e = dict(e0, ENOMOTO_T_MIP_SEED=s)
            if a != "def": e["ENOMOTO_MIP_BADINC"] = a
            t0 = time.time(); L = []; z = None; src = None; done = False
            pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(MAIN / ".miplib_cache" / f"{p}.mps"), "--time-limit", "600", "--threads", "1"], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, cwd="/")
            for l in pr.stderr:
                L.append(l); f = l.rstrip("\n").split("\t")
                if f[0].startswith("RHSTAT inc"): z, src = float(f[2]), f[1]
                if f[0] == "RHSTAT main" and f[1] == "RINS": done = True; break
            pr.kill(); pr.wait()
            with gzip.open(D / "logs" / f"rp_{a}_{p}_s{s}.log.gz", "wt") as g: g.writelines(L)
            tr = [l.split("SUBFIX ")[1].strip() for l in L if "SUBFIX RENS try" in l]
            with open(out, "a") as g: g.write(json.dumps({"arm": a, "problem": p, "seed": int(s), "z": z, "from": src, "root_done": done, "wall": round(time.time() - t0, 1), "tries": tr}) + "\n")
            print(a, p, s, z, src, done, round(time.time() - t0, 1), flush=True)
