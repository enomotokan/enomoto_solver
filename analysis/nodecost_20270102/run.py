"""節の手間の内訳を採る: 問題ごとに既定と計装 (diag.patch の版) を同じ台で続けて直列に解く。
python3 run.py <既定の版の python/> <計装の版の python/> <結果.jsonl> <1T の秒> <4T の秒> <種,..> <問題,..> <腕,..> [節の上限]
腕: def (既定)、nc (計装の版 + ENOMOTO_MIP_NODEPROF=k + ENOMOTO_MIP_XPROF=1)、ncoff (計装の版・診断なし)、hi (HiGHS 1.16.1、既定の設定・相対ギャップ 0)。後ろに 4 を付けると 4 スレッド。
腕の順は種と問題ごとにずらす。済んだ組は飛ばす。診断の行は <結果>.log/ に残す。子プロセスの CPU 秒も記録する。"""
import json, os, resource, subprocess, sys, time
PB, PN, O, T1, T4 = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
SEEDS, PR, ARMS = sys.argv[6].split(","), sys.argv[7].split(","), sys.argv[8].split(",")
NL = sys.argv[9] if len(sys.argv) > 9 else None
R = "/home/user/enomoto_solver"
W = '''
import sys, time, json, os
a, f, tl, th, seed, nl = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
if a == "hi":
    import highspy
    h = highspy.Highs(); h.setOptionValue("time_limit", tl); h.setOptionValue("threads", th); h.setOptionValue("random_seed", seed); h.setOptionValue("mip_rel_gap", 0.0)
    h.setOptionValue("log_file", ""); h.readModel(f); t = time.perf_counter(); h.run(); t = time.perf_counter() - t; i = h.getInfo()
    print(json.dumps(dict(status=h.modelStatusToString(h.getModelStatus()), time=t, nodes=i.mip_node_count, objective=i.objective_function_value, bound=i.mip_dual_bound, iters=i.simplex_iteration_count)))
else:
    from pathlib import Path
    from enomoto_solver import benchmark_highs as bh
    m = bh._read_our_model(Path(f))[0]
    t = time.perf_counter(); r = m.solve(None, False, tl, None, int(nl) if nl != "-" else None, th); t = time.perf_counter() - t
    print(json.dumps(dict(status=r["status"], time=t, nodes=r.get("nodes"), objective=r["objective"], bound=r["best_bound"])))
'''
done = {(d["arm"], d["p"], d["seed"]) for d in map(json.loads, open(O))} if os.path.exists(O) else set()
os.makedirs(O + ".log", exist_ok=True)
for s in SEEDS:
    for i, p in enumerate(PR):
        k = (i + int(s)) % len(ARMS)
        for a in ARMS[k:] + ARMS[:k]:
            if (a, p, s) in done: continue
            th = 4 if a.endswith("4") else 1; b = a.rstrip("4"); tl = T4 if th == 4 else T1
            env = {k_: v for k_, v in os.environ.items() if not k_.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=PN if b.startswith("nc") else PB, ENOMOTO_T_MIP_SEED=s, ENOMOTO_MIP_LOG="1")
            if b == "nc": env.update(ENOMOTO_MIP_NODEPROF="k", ENOMOTO_MIP_XPROF="1")
            c0 = resource.getrusage(resource.RUSAGE_CHILDREN); t = time.time()
            r = subprocess.run([sys.executable, "-c", W, b, f"{R}/.miplib_cache/{p}.mps", str(tl), str(th), s, NL or "-"], env=env, capture_output=True, text=True, cwd="/")
            c1 = resource.getrusage(resource.RUSAGE_CHILDREN)
            d = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash", "err": r.stderr[-600:]})
            L = (r.stdout if b == "hi" else r.stderr).splitlines()
            open(f"{O}.log/{p}.{a}.s{s}.txt", "w").write("\n".join(l[:400] for j, l in enumerate(L) if l.startswith(("NC", "NODEPROF")) or "node diag" in l or "tree search with" in l or j >= len(L) - (200 if b == "hi" else 60)))
            q = dict(arm=a, p=p, seed=s, tl=tl, wall=round(time.time() - t, 2), cpu=round(c1.ru_utime + c1.ru_stime - c0.ru_utime - c0.ru_stime, 2), load=round(os.getloadavg()[0], 2), **d)
            open(O, "a").write(json.dumps(q, ensure_ascii=False) + "\n"); print(p, a, s, q["status"], q.get("time"), q.get("nodes"), q.get("objective"), q.get("bound"), flush=True)
print("RUNDONE")
