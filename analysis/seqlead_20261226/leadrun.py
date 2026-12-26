"""MIP を 1T で始め、根の LP が終わったら止める: python leadrun.py <出力の jsonl> <秒> <種,種> 問題...。直列に回し、同じ (問題, 種) の既定と G5SEQ_LEAD=1 を続けて解く (順は交互)
1 行に、根の LP の秒・反復・手間、根の LP の中の LCG (ROOTLCG l) の行、G5SEQ の競いの行 (根の LP の始まりの後だけ) を入れる。済んだ行は飛ばす"""
import json, os, re, signal, subprocess, sys, time
W = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(W)); out, tl, seeds = f"{W}/{sys.argv[1]}", sys.argv[2], sys.argv[3].split(",")
done = {(j["p"], j["seed"], j["arm"]) for j in map(json.loads, open(out))} if os.path.exists(out) else set()
ARMS = os.environ.get("ARMS", "def,lead").split(",")  # ARMS=same,samelead で G5SEQ_SAME=1 の上の LEAD
def one(p, sd, arm):
    if (p, sd, arm) in done: return
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(ENOMOTO_DEBUG_RACE="1", PYTHONPATH=f"{R}/python")
    if arm.endswith("lead"): e["ENOMOTO_MIP_G5SEQ_LEAD"] = "1"
    if arm.startswith("same"): e["ENOMOTO_MIP_G5SEQ_SAME"] = "1"
    q = subprocess.Popen([sys.executable, f"{R}/analysis/comp07_20261225/onerun.py", p, "1", sd, tl], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace")
    d = {"p": p, "seed": sd, "arm": arm, "race": []}; on = False
    for l in q.stderr:
        if l.startswith("MIP: solving the root LP"): on = True; d["start"] = l.split("(")[1].split("s")[0]
        if on and ("G5SEQ" in l or "Ruiz factors" in l): d["race"].append(l.strip()[:230])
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
    open(out, "a").write(json.dumps(d) + "\n")
for a, sd in enumerate(seeds):
    for i, p in enumerate(sys.argv[4:]):
        for arm in ARMS[::-1 if (a + i) % 2 else 1]: one(p, sd, arm)
