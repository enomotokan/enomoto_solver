"""2 つ以上の版を同じ問題で交互に回して秒を比べる (直列): python3 ab.py <出力 jsonl> <版,版,..> <回数> <問題:節点の上限,..> <x1,q1,..>
回ごとに版の順を入れ替える。道筋 (状態・ノード・目的値・下界・lp_iters) が全部同じかも見る。続きから回れる。
python3 ab.py sum <出力 jsonl> <土台> <新> で、組 (問題 × 並び) ごとの中央値の比と、幾何平均 (組の引き直しの 95%)。"""
import json, math, os, random, statistics as st, subprocess, sys
R = "/home/user/enomoto_solver"
def rows(f): return [json.loads(l) for l in open(f)] if os.path.exists(f) else []
if sys.argv[1] == "sum":
    D = {}
    for r in rows(sys.argv[2]): D.setdefault((r["p"], r["var"]), {}).setdefault(r["ver"], []).append(r)
    a, b = sys.argv[3:5]; L = []
    for k, d in sorted(D.items()):
        if a not in d or b not in d: continue
        same = len({(x["status"], x["nodes"], x["obj"], x["bound"], x["lp_iters"]) for x in d[a] + d[b]}) == 1
        ta, tb = [[x["time"] for x in d[v]] for v in (a, b)]; q = st.median(tb) / st.median(ta); L.append(math.log(q))
        print(k[0], k[1], f"{st.median(ta):.2f} → {st.median(tb):.2f} 比 {q:.3f} (最小どうし {min(tb)/min(ta):.3f}、回 {len(ta)}/{len(tb)})", "道筋同じ" if same else "**道筋が違う**")
    random.seed(1); B = sorted(st.mean(random.choices(L, k=len(L))) for _ in range(10000))
    print(f"幾何平均 {math.exp(st.mean(L)):.4f} [{math.exp(B[250]):.4f}, {math.exp(B[9750]):.4f}] 組 {len(L)}"); sys.exit()
O, VS, N, PR, VAR = sys.argv[1], sys.argv[2].split(","), int(sys.argv[3]), [x.split(":") for x in sys.argv[4].split(",")], sys.argv[5].split(",")
done = {(r["p"], r["var"], r["ver"], r["rep"]) for r in rows(O)}
for rep in range(N):
    for i, (p, n) in enumerate(PR):
        for v in VAR:
            f = next((x for x in (f"{R}/.miplib_cache/{p}.mps", f"/home/user/miplib_dl/{p}.mps") if os.path.exists(x))) if v == "x1" else f"/home/user/miplib_perm/{p}__v{v[1:]}.mps"
            for ver in (VS if (rep + i) % 2 == 0 else VS[::-1]):
                if (p, v, ver, rep) in done: continue
                env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
                env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=f"/home/user/es_ab/{ver}/python", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_NODE_LIMIT=n, ENOMOTO_MIP_DYNCOUNT="lp")
                r = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", "100000", "--threads", "1"], env=env, capture_output=True, text=True, cwd="/")
                d = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
                dc = next((json.loads(l[9:]) for l in r.stderr.splitlines() if l.startswith("DYNCOUNT {")), {})
                with open(O, "a") as g: g.write(json.dumps(dict(p=p, var=v, ver=ver, rep=rep, limit=n, status=d.get("status"), nodes=d.get("nodes"), obj=d.get("objective"), bound=d.get("bound"), time=d.get("time"), lp_iters=dc.get("lp_iters"))) + "\n")
print("ABDONE")
