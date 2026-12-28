"""python3 aa.py <始め-終わり>: pk1 で base1・cap1・base2 (base1 の写し) を順を回しながら比べる"""
import json, os, resource, subprocess, sys
R = "/home/user/enomoto_solver"; V = ["base1", "cap1", "base2"]
for i in range(*map(int, sys.argv[1].split("-"))):
    for v in V[i % 3:] + V[:i % 3]:
        env = {**{k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}, "PYTHONPATH": f"/home/user/es_v/{v}/python", "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_T_MIP_SEED": "1"}
        c0 = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
        o = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/pk1.mps", "--time-limit", "200", "--threads", "1"], env=env, capture_output=True, text=True)
        r = next(json.loads(l) for l in reversed(o.stdout.splitlines()) if l.startswith("{"))
        d = {"i": i, "v": v, "cpu": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - c0, 2), "nodes": r.get("nodes")}
        print(d, flush=True); open("aa.jsonl", "a").write(json.dumps(d) + "\n")
