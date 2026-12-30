import json, random, sys, os
from pathlib import Path
W = Path("/home/user/enomoto_solver"); sys.path.insert(0, str(W / "scripts")); import run_miplib_benchmark as rb
A = json.load(open(W / "analysis/rel240g_20261228/problems.json"))["all"]; P = set(open("/home/user/p20/p58.txt").read().split())
R = random.Random(1231).sample(sorted(set(A) - P), 30); print(len(A), len(set(A) & P), len(R)); print(" ".join(R))
json.dump(R, open(W / "analysis/verdiff_20261231/pick30.json", "w"), indent=0)
bad = []
for p in R:
    try: print(p, os.path.getsize(rb.fetch(p, W / ".miplib_cache")) // 1024, "KB")
    except Exception as e: bad.append(p); print("取れない", p, repr(e)[:100])
print("bad", bad)
