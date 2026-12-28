"""python3 ab.py <始め-終わり> <問題...>: base1 と pidx を同じ台で交互に走らせ、自分の CPU 秒を比べる (1T、種 1)"""
import json, os, resource, subprocess, sys
R = "/home/user/enomoto_solver"
for p in sys.argv[2:]:
    for i in range(*map(int, sys.argv[1].split("-"))):
        for v in (("base1", "pidx") if i % 2 == 0 else ("pidx", "base1")):
            env = {**{k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}, "PYTHONPATH": f"/home/user/es_v/{v}/python", "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1"}
            c0 = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
            o = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{p}.mps", "--time-limit", "200", "--threads", "1"], env=env, capture_output=True, text=True)
            cpu = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - c0
            r = next(json.loads(l) for l in reversed(o.stdout.splitlines()) if l.startswith("{"))
            d = {"p": p, "i": i, "v": v, "cpu": round(cpu, 2), "nodes": r.get("nodes"), "obj": r.get("objective"), "st": r.get("status")}
            print(json.dumps(d), flush=True); open("ab.jsonl", "a").write(json.dumps(d) + "\n")
