"""根のカットのループの終わりまで回して止め、根の値・ラウンド・秒を拾う (既存の環境変数だけの腕、数え)。python3 arms.py 作業木 出力.jsonl 種の列 問題の列 [腕の列]"""
import json, os, re, subprocess, sys, time, glob
from pathlib import Path
R = Path(__file__).resolve().parents[2]; WT, OUT, SD, PB = sys.argv[1], sys.argv[2], sys.argv[3].split(","), sys.argv[4].split(",")
P = {"ENOMOTO_MIP_CUTSEL_PROBE_ALT": "NSP"}; H = "ENOMOTO_T_MIP_CUT_PHASE2_MAXPAR"
ARMS = {"def": {}, "P": P, "h3": {H: "0.3"}, "h1": {H: "0.1"}, "Ph3": dict(P, **{H: "0.3"}), "Ph1": dict(P, **{H: "0.1"})}
use = sys.argv[5].split(",") if len(sys.argv) > 5 else list(ARMS)
for pb in PB:
    f = glob.glob(f"{R}/.miplib_cache/{pb}.mps*")[0]
    for s in SD:
        for a in use:
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(ARMS[a], OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"{WT}/python", ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1")
            p = subprocess.Popen([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", "300", "--threads", "1"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            d = dict(p=pb, s=int(s), arm=a); t0 = time.time()
            for l in p.stdout:
                if m := re.search(r"cut round (\d+): (\d+) cuts \(of (\d+),.*LP rows (\d+).*\(([\d.]+)s\)$", l): d.update(rounds=int(m[1]) + 1, last=int(m[2]), rows=int(m[4]), sec=float(m[5]))
                if m := re.search(r"cut loop done: (\d+) cuts added, (\d+) in LP, pool (\d+).*obj (\S+) -> (\S+)", l): d.update(added=int(m[1]), inlp=int(m[2]), pool=int(m[3]), lp0=float(m[4]), root=float(m[5])); break
                if time.time() - t0 > 200: break
            p.kill(); p.wait(); print(d, flush=True); open(OUT, "a").write(json.dumps(d) + "\n")
