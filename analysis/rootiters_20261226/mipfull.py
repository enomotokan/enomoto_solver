"""既定と LCGZERO=l を MIP として最後まで解く: python mipfull.py <出力> <並列> <秒> 問題...。同じ問題の 2 腕は続けて回し、順は問題ごとに替える。済んだ行は飛ばす"""
import json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
W = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(W)); out, par, tl = f"{W}/{sys.argv[1]}", int(sys.argv[2]), sys.argv[3]
done = {(j["name"], j["arm"]) for j in map(json.loads, open(out))} if os.path.exists(out) else set()
def one(t):
    i, p = t
    for arm in (("d", "l"), ("l", "d"))[i % 2]:
        if (p, arm) in done: continue
        e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e["PYTHONPATH"] = f"{R}/python"
        if arm == "l": e["ENOMOTO_MIP_LCGZERO"] = "l"
        q = subprocess.run([sys.executable, f"{R}/analysis/comp07_20261225/onerun.py", p, "1", "1", tl], env=e, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        l = q.stdout.strip().splitlines(); j = json.loads(l[-1]) if q.returncode == 0 and l else {"name": p, "status": f"rc{q.returncode}"}
        j["arm"] = arm; open(out, "a").write(json.dumps(j) + "\n")
with ThreadPoolExecutor(par) as ex: list(ex.map(one, enumerate(sys.argv[4:])))
