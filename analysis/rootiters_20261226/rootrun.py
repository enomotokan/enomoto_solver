"""MIP を 1T・種 1 で始め、根の LP が終わったら止める: python rootrun.py <出力の jsonl> <並列> <秒> <名=値,... か -> 問題...
1 行に、根の LP の秒・反復・手間、根の LP の中の LCG (ROOTLCG l) の行、G5SEQ の競いの行 (根の LP の始まりの後だけ) を入れる。済んだ行は飛ばす"""
import json, os, re, signal, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
W = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(W)); out, par, tl, env = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
done = {(j["p"], j["env"]) for j in map(json.loads, open(f"{W}/{out}"))} if os.path.exists(f"{W}/{out}") else set()
def one(p):
    if (p, env) in done: return
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(ENOMOTO_DEBUG_RACE="1", PYTHONPATH=f"{R}/python"); e.update(dict(x.split("=", 1) for x in env.split(",")) if env != "-" else {})
    q = subprocess.Popen([sys.executable, f"{R}/analysis/comp07_20261225/onerun.py", p, "1", "1", tl], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace")
    d = {"p": p, "env": env, "race": []}; on = False
    for l in q.stderr:
        if l.startswith("MIP: solving the root LP"): on = True; d["start"] = l.split("(")[1].split("s")[0]
        if on and l.startswith("MIP G5SEQ"): d["race"].append(l.strip()[:230])
        if on and "ROOTLCG l: in the root LP" in l:
            m = re.search(r"LP: (\d+) LCG runs, ([\d.]+)s, closed (\w+), solutions (\d+), learned (\d+); LCG hits/n (\S+)", l); d.update(lcg_runs=int(m[1]), lcg_s=float(m[2]), closed=m[3], sols=int(m[4]), learned=int(m[5]), hits=m[6])
        m = re.search(r"this LP only: wall ([\d.]+)s, counted ([\d.]+)s", l) if on else None
        if m: d.update(lcg_wall=float(m[1]), lcg_cnt=float(m[2]))
        m = re.match(r"MIP: root LP (\S+) \((\d+) iters, ([\d.]+)s\)", l) if on else None
        if m: d.update(z=m[1], iters=int(m[2]), end=float(m[3]))
        m = re.match(r"MIP: root LP work: ([\d.]+) tick-s \(\d+ iters, ([\d.]+)s", l) if on else None
        if m: d.update(ticks=float(m[1]), lp_s=float(m[2])); break
        if on and "root LP stopped" in l: d["stopped"] = l.strip()[:120]; break
    q.send_signal(signal.SIGKILL); q.wait()
    open(f"{W}/{out}", "a").write(json.dumps(d) + "\n")
with ThreadPoolExecutor(par) as ex: list(ex.map(one, sys.argv[5:]))
