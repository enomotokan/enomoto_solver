"""腕ごとの 回数/改善/手間 を既定と試作で比べる (4T)。PKG=<置き場> python3 logarms.py > logarms.out"""
import json, os, re, subprocess, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]
env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=os.environ["PKG"], ENOMOTO_MIP_THREADS="4", ENOMOTO_MIP_LOG="1")
for p, S in (("pk1", range(1, 10)), ("gen-ip054", (1, 5, 9))):
    f = next(str(x) for x in (R / f".miplib_cache/{p}.mps", Path(f"/home/user/mps_bench/{p}.mps")) if x.exists())
    for s in S:
        for t in (("def", "rot") if s % 2 else ("rot", "def")):
            e = {**env, "ENOMOTO_T_MIP_SEED": str(s), **({"ENOMOTO_MIP_ALNSROT": "1"} if t == "rot" else {})}
            pr = subprocess.run([sys.executable, str(R / "scripts/run_miplib_benchmark.py"), "--worker-ours", f, "--time-limit", "300", "--threads", "4"], env=e, capture_output=True, text=True, cwd="/")
            r = next(json.loads(l) for l in reversed(pr.stdout.strip().splitlines()) if l.startswith("{"))
            inc = re.findall(r"new incumbent (\S+) at node (\d+) \(([\d.]+)s\) \[(.*?)\]", pr.stderr)
            print(p, s, t, r["status"], r["nodes"], round(r["time"], 1), "最後の解", inc[-1:], "|", " || ".join(l.strip()[:260] for l in pr.stderr.splitlines() if "ALNS-CP" in l), flush=True)
