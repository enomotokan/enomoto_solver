"""終わりの判定の確かめ: python limsweep.py <出力> <版,版..> → 4T で、解ける時間の前後に上限を置いて回し、「解 = 下界なのに時間切れ」の回と、最適と返した値の食い違いを数える"""
import json, os, subprocess, sys
R = "/home/user/enomoto_solver"
P = {"neos17": 4, "binkar10_1": 6, "beasleyC3": 9, "neos-3046615-murg": 9, "neos-911970": 10, "mas76": 11, "pg": 11, "neos-1445765": 12, "timtab1": 16, "air05": 17, "eil33-2": 18, "roll3000": 18, "ns1830653": 20, "rmatr100-p10": 21}
O, V = sys.argv[1], sys.argv[2].split(",")
ref = {}
for l in open(R + "/analysis/par4_20261228/out/survey.jsonl"):
    r = json.loads(l)
    if r["result"]["status"] == "optimal": ref[r["p"]] = r["result"]["objective"]
bad = {v: 0 for v in V}; wr = {v: 0 for v in V}; n = {v: [0, 0] for v in V}
for i in range(10):
    for p, t in P.items():
        f = next(x for x in (f"{R}/.miplib_cache/{p}.mps", f"/home/user/miplib_dl/{p}.mps") if os.path.exists(x))
        tl = t * (0.35 + 0.08 * i)
        for v in (V if i % 2 == 0 else V[::-1]):
            env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=f"/home/user/es_ab/{v}/python", ENOMOTO_T_MIP_SEED=str(i + 1), ENOMOTO_MIP_THREADS="4", ENOMOTO_MIP_LOG="1")
            q = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", f"{tl:.2f}", "--threads", "4"], env=env, capture_output=True, text=True, cwd="/")
            d = json.loads([l for l in q.stdout.splitlines() if l.startswith("{")][-1]); d.pop("trace", None)
            z, b, st = d.get("objective"), d.get("bound"), d["status"]
            eq = z is not None and b is not None and abs(z - b) <= 1e-9 * max(1, abs(z))
            n[v][0] += 1; n[v][1] += st == "optimal"
            bad[v] += st != "optimal" and eq
            w = (st == "optimal" and abs(z - ref[p]) > 1e-6 * max(1, abs(ref[p]))) or (b is not None and b > ref[p] + 1e-6 * max(1, abs(ref[p])))
            wr[v] += bool(w)
            c = sum("reporting the search as complete" in l for l in q.stderr.splitlines())
            open(O, "a").write(json.dumps(dict(v=v, p=p, i=i, tl=tl, st=st, z=z, b=b, eq=eq, wrong=bool(w), closed=c)) + "\n")
for v in V: print(v, "回", n[v][0], "最適", n[v][1], "解=下界で時間切れ", bad[v], "食い違い", wr[v])
