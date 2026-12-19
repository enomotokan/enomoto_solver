"""SYMKEEP=cx の固定の手間の内訳 (HEAD5 の依頼 2、2026-12-10): python prof.py 出力.jsonl 問題 [...]
1T・種 1・60 秒で、腕 base (既定) / c / x / cx を順に解き、総時間・前処理の秒と SYMKEEP の秒の行 (front・x・数え) を 1 行の JSON に残す。
WT (既定 /home/user/es_rel240b) の版で解く。同時に 1 つ。"""
import json, os, re, subprocess, sys, time
from pathlib import Path
WT = Path(os.environ.get("WT", "/home/user/es_rel240b"))
ARMS = {"base": {}, "c": {"ENOMOTO_MIP_SYMKEEP": "c"}, "x": {"ENOMOTO_MIP_SYMKEEP": "x"}, "cx": {"ENOMOTO_MIP_SYMKEEP": "cx"}}
arms = os.environ.get("ARMS", "base,c,x,cx").split(",")
out = sys.argv[1]
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
KEEP = re.compile(r"SYMKEEP|MIP: symmetry: [0-9]+ generators|presolve (done|finished)|MIP: presolve:.*s\)|SYMPROF")
for p in sys.argv[2:]:
    for arm in arms:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update(ARMS[arm]); env.update({"ENOMOTO_MIP_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1", "ENOMOTO_MIP_LOG": "1", "ENOMOTO_MIP_SYMPROF": "1"})
        t0 = time.time()
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"),
                            "--time-limit", "60", "--threads", "1"], cwd=WT, env=env, capture_output=True, text=True)
        try: res = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "crash", "rc": r.returncode}
        keep = [l if "SYMKEEP" in l else l[:300] for l in r.stderr.splitlines() if KEEP.search(l)]
        row = {"p": p, "arm": arm, "commit": commit, "status": res.get("status"), "time": round(res.get("time") or 0, 3), "nodes": res.get("nodes"),
               "obj": res.get("objective"), "root_lp_time": res.get("root_lp_time"), "keep": keep, "wall": round(time.time() - t0, 2)}
        print(p, arm, row["status"], row["time"], row["nodes"], flush=True)
        with open(out, "a") as f: f.write(json.dumps(row, ensure_ascii=False) + "\n")
