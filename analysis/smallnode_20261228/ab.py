"""道筋の同じ 2 つの版の秒を、節点の上限つきで交互に比べる (1T・種 1・直列)。python3 ab.py <前の python/> <後の python/> <結果.jsonl> <回数> <問題:節点の上限,..> [同時に回す本数 1]
回ごとに始める版を入れ替える。最後に、問題ごとの秒の比 (幾何平均と回ごとの範囲) と道筋 (状態・ノード・目的値・下界・LP 反復) の一致を出す"""
import json, math, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
V, O, N, PR = sys.argv[1:3], sys.argv[3], int(sys.argv[4]), [x.split(":") for x in sys.argv[5].split(",")]; J = int(sys.argv[6]) if len(sys.argv) > 6 else 1
R = "/home/user/enomoto_solver"; K = ("status", "nodes", "obj", "bound", "lp_iters")
def one(v, p, n):
    env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=V[v], ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_NODE_LIMIT=n, ENOMOTO_MIP_DYNCOUNT="lp")
    r = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{p}.mps", "--time-limit", "100000", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
    d = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "err": r.stderr[-500:]})
    dc = next((json.loads(l[9:]) for l in r.stderr.splitlines() if l.startswith("DYNCOUNT {")), {})
    return dict(v=v, p=p, limit=n, status=d.get("status"), nodes=d.get("nodes"), obj=d.get("objective"), bound=d.get("bound"), lp_iters=dc.get("lp_iters"), time=d.get("time"), err=d.get("err"))
def job(x):
    r, i, (p, n) = x; q = {v: one(v, p, n) for v in ((0, 1) if (r + i) % 2 == 0 else (1, 0))}
    with open(O, "a") as f: [f.write(json.dumps(dict(q[v], r=r), ensure_ascii=False) + "\n") for v in q]
    return p, q
D = {}
with ThreadPoolExecutor(J) as ex:
    for p, q in ex.map(job, [(r, i, x) for r in range(N) for i, x in enumerate(PR)]): D.setdefault(p, []).append(q)
L = []
for p, Q in D.items():
    l = [math.log(q[1]["time"] / q[0]["time"]) for q in Q]; m = sum(l) / len(l); L.append(m)
    print(f"{p:24s} 秒 {sum(q[0]['time'] for q in Q)/len(Q):.2f} → {sum(q[1]['time'] for q in Q)/len(Q):.2f} 比 {math.exp(m):.3f} ({math.exp(min(l)):.3f}〜{math.exp(max(l)):.3f}) 道筋", "同じ" if all(q[0][k] == q[1][k] for q in Q for k in K) else "違う", Q[0][0]["status"], Q[0][0]["nodes"])
print(f"全体 {math.exp(sum(L)/len(L)):.3f}\nABDONE")
