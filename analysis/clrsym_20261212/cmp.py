"""CLRSYM の比べ: 既定 (def) と ENOMOTO_MIP_CLRSYM=1 (clr) を、chromaticindex 2 問 (1T・4T、種 1〜3) と
ほかの対称な問題 (1T、種 1) で、上限 120 秒で回す。同じ (問題, T, 種) の 2 腕は続けて回す。
python analysis/clrsym_20261212/cmp.py → analysis/clrsym_20261212/res_cmp.jsonl (途中から続けられる)"""
import json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
OUT = D / "res_cmp.jsonl"
rows = [json.loads(l) for l in OUT.read_text().splitlines()] if OUT.exists() else []
done = {(r["problem"], r["threads"], r["seed"], r["cfg"]) for r in rows}
TL = 120
commit = subprocess.run(["git", "rev-parse", "--short=9", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
JOBS = [(p, t, s) for p in ("chromaticindex512-7", "chromaticindex1024-7") for t in (1, 4) for s in (1, 2, 3)]
JOBS += [(p, 1, 1) for p in ("cod105", "fhnw-binpack4-4", "bnatt400", "bnatt500", "noswot")]
for (p, th, seed) in JOBS:
    for cfg in (("def", "clr") if seed % 2 else ("clr", "def")):
        if (p, th, seed, cfg) in done: continue
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
        env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_LOG": "1"})
        if cfg == "clr": env["ENOMOTO_MIP_CLRSYM"] = "1"
        t0 = time.time()
        pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", str(TL), "--threads", str(th)],
                            cwd=WT, env=env, capture_output=True, text=True, timeout=TL + 600)
        try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
        except Exception: res = {"status": "crash", "returncode": pr.returncode}  # noqa: BLE001
        res.pop("trace", None)
        m = re.search(r"CLRSYM: .*fixed (\d+) columns", pr.stderr)
        r = {"problem": p, "threads": th, "seed": seed, "cfg": cfg, "result": res, "clr_fixed": int(m.group(1)) if m else 0,
             "prelcg_closed": "PRELCG round" in pr.stderr and "closed: the solution" in pr.stderr, "commit": commit, "wall": round(time.time() - t0, 1)}
        with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
        print(p, th, seed, cfg, res.get("status"), res.get("objective"), round(res.get("time") or 0, 1), r["clr_fixed"], flush=True)
print("CMP_DONE", flush=True)
