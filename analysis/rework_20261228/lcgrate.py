"""4T の LCG の探索の、手間あたりの CPU 秒を 2 つの版で交互に比べる (4T は道筋が回ごとに変わるので、秒や終わりの状態では比べない)。
手間の数えは 2 つの版で同じ (省いた計算の分も足す) なので、同じ手間に使う CPU 秒の比が速さの比になる。ただし仕事の混ざり方は回ごとに変わる。
python3 lcgrate.py <前の python/> <後の python/> <結果.jsonl> <回数> <秒> <問題,..>
診断 ENOMOTO_MIP_TKSCAN の段 `lcg` (探索 1 回ごと。正味の CPU 秒・正味の手間の秒) を使う"""
import json, math, os, subprocess, sys
V, O, N, TL, PR = sys.argv[1:3], sys.argv[3], int(sys.argv[4]), sys.argv[5], sys.argv[6].split(",")
R = "/home/user/enomoto_solver"
def one(v, p):
    env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=V[v], ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_TKSCAN="1")
    r = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{p}.mps", "--time-limit", TL, "--threads", "4"], env=env, capture_output=True, text=True, cwd="/")
    d = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {})
    t = [json.loads(l[7:]) for l in r.stderr.splitlines() if l.startswith("TKSCAN {")]
    l = t[-1].get("lcg", [0] * 5) if t else [0] * 5
    return dict(v=v, p=p, status=d.get("status"), obj=d.get("objective"), bound=d.get("bound"), time=d.get("time"), lcg_n=l[0], cpu=l[1], tick=l[2], panic=r.stderr.count("panicked"))
D = {p: [] for p in PR}
for k in range(N):
    for i, p in enumerate(PR):
        q = {v: one(v, p) for v in ((0, 1) if (k + i) % 2 == 0 else (1, 0))}
        with open(O, "a") as f: [f.write(json.dumps(dict(q[v], r=k), ensure_ascii=False) + "\n") for v in q]
        D[p].append(q)
L = []
for p, Q in D.items():
    Q = [q for q in Q if q[0]["tick"] and q[1]["tick"]]
    if not Q: print(p, "LCG なし"); continue
    l = [math.log(q[1]["cpu"] / q[1]["tick"] * q[0]["tick"] / q[0]["cpu"]) for q in Q]; m = sum(l) / len(l); L.append(m)
    print(f"{p:22s} CPU {sum(q[0]['cpu'] for q in Q)/len(Q):.1f} / {sum(q[1]['cpu'] for q in Q)/len(Q):.1f} 秒、手間あたり {[round(q[0]['cpu']/q[0]['tick'],3) for q in Q]} → {[round(q[1]['cpu']/q[1]['tick'],3) for q in Q]} 比 {math.exp(m):.3f} ({math.exp(min(l)):.3f}〜{math.exp(max(l)):.3f}) panic {sum(q[v]['panic'] for q in Q for v in q)}")
if L: print(f"全体 {math.exp(sum(L)/len(L)):.3f}\nRATEDONE")
