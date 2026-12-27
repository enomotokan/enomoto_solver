"""既定 (d) と SAME+LEAD (sl) を MIP として最後まで解く (1T): python mipab.py <出力> <並列> <秒> <種,種> 問題...。同じ (問題, 種) の 2 腕は続けて回し、順は替える。済んだ行は飛ばす
腕は環境変数 ARMS で替える (既定 d,sl。s は SAME だけ、tk は写しの手間を数える G5SEQ_TICKS だけ、sltk は SAME+LEAD+TICKS)
行には、結果のほかに、反復の一番多い根の LP の終わりの秒 (root)、手間の合計 (tick)、G5SEQ の比べの回数 (races)、写しの勝ちの回数 (won)、写しの手間の和 (copyw)、根の LP の手間 (rootw)、根の解探しの予算 (rootcap) を入れる"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
W = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(os.path.dirname(W)); out, par, tl = f"{W}/{sys.argv[1]}", int(sys.argv[2]), sys.argv[3]
done = {(j["name"], j["seed"], j["arm"]) for j in map(json.loads, open(out))} if os.path.exists(out) else set()
ARMS = os.environ.get("ARMS", "d,sl").split(",")
ENV = {"d": [], "sl": ["SAME", "LEAD"], "s": ["SAME"], "tk": ["TICKS"], "sltk": ["SAME", "LEAD", "TICKS"]}
def one(t):
    i, (p, sd) = t
    for arm in ARMS[i % len(ARMS):] + ARMS[:i % len(ARMS)]:
        if (p, sd, arm) in done: continue
        e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=f"{R}/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_DEBUG_RACE="1")
        e.update({f"ENOMOTO_MIP_G5SEQ_{x}": "1" for x in ENV[arm]})
        q = subprocess.run([sys.executable, f"{R}/analysis/comp07_20261225/onerun.py", p, "1", sd, tl], env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
        l = q.stdout.strip().splitlines(); j = json.loads(l[-1]) if q.returncode == 0 and l else {"name": p, "status": f"rc{q.returncode}"}
        g = q.stderr; m = max(re.findall(r"MIP: root LP \S+ \((\d+) iters, ([\d.]+)s\)", g), key=lambda a: int(a[0]), default=None); k = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", g, re.M)
        j.update(seed=sd, arm=arm, root=float(m[1]) if m else None, iters=int(m[0]) if m else None, tick=float(k[-1]) * 1e-9 if k else None, races=g.count("G5SEQ scale: unscaled"), won=g.count("scaled copy won"),
                 copyw=round(sum(map(float, re.findall(r"the scaled copy's work ([\d.]+)", g))), 3), rootw=[float(x) for x in re.findall(r"MIP: root LP work: ([\d.]+)", g)][:8], rootcap=[float(x) for x in re.findall(r"ROOTCAP h: root heuristics budget ([\d.]+)s", g)][:8])
        open(out, "a").write(json.dumps(j) + "\n")
J = [(p, s) for s in sys.argv[4].split(",") for p in sys.argv[5:]]
with ThreadPoolExecutor(par) as ex: list(ex.map(one, enumerate(J)))
