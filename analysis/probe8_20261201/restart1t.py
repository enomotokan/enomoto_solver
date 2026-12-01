"""根で予算に掛かったプロービングがある P の問題を、1 スレッド・種 1・60 秒 (決定的) で最後まで解き、既定と PRB_RESUME のノード数・時間・再スタートの後のプロービングを比べる: python restart1t.py → restart1t.jsonl"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
R = D.parents[1]
PROBS = ["air03", "eil33-2", "nw04", "bppc4-08", "neos-960392", "physiciansched6-2"]
CODE = """
import sys, json
from pathlib import Path
from enomoto_solver import benchmark_highs as bh
_, lp = bh._load_lp(Path(sys.argv[1]))
m, _, _ = bh._build_our_model(lp)
import time; t0 = time.time()
r = m.solve(None, False, 60, None, None, 1, True)
el = time.time() - t0
print("@@R", json.dumps({k: getattr(r, k, None) for k in ("status", "objective", "nodes", "best_bound")} | {"time": el}, default=str))
"""
with open(D / "restart1t.jsonl", "a") as fo:
    for p in PROBS:
        for tag, extra in (("def", {}), ("res", {"ENOMOTO_MIP_PRB_RESUME": "1"})):
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", **extra)
            o = subprocess.run([sys.executable, "-c", CODE, str(R / ".miplib_cache" / f"{p}.mps")], env=env, cwd=R, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.decode(errors="replace")
            probes = [tuple(map(int, m)) for m in re.findall(r"probing: (\d+) of (\d+) binaries probed \(\d+ passes\), (\d+) fixed, (\d+) bounds tightened", o)]
            res = re.findall(r"@@R (.*)", o)
            rec = {"problem": p, "tag": tag, "probes": probes, "restarts": len(re.findall(r"MIP: restart \d+ \(", o)), "result": json.loads(res[-1]) if res else None}
            fo.write(json.dumps(rec) + "\n"); fo.flush()
            print(p, tag, rec["restarts"], rec["result"], probes, flush=True)
