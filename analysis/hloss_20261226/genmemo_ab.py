"""経路集約の覚え (GENMEMO) の切・入を同じビルドで交互に測る。使い方: genmemo_ab.py <版の木> <出力> <回数> <ノードの上限 (0 = なし)> <問題...>"""
import subprocess, json, os, sys, resource
W, out, n, nl = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
for p in sys.argv[5:]:
    for k in range(n):
        for v in (("0", "1") if k % 2 == 0 else ("1", "0")):
            e = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
            e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_GENMEMO=v)
            if nl != "0":
                e["ENOMOTO_MIP_NODE_LIMIT"] = nl
            a = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
            r = subprocess.run(["python3", W + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"/home/user/enomoto_solver/.miplib_cache/{p}.mps", "--time-limit", "300", "--threads", "1"], env=e, cwd="/", capture_output=True, text=True).stdout
            q = resource.getrusage(resource.RUSAGE_CHILDREN)
            j = json.loads([l for l in r.splitlines() if l.startswith("{")][-1])
            open(out, "a").write(json.dumps(dict(p=p, nl=nl, k=k, v=v, time=j["time"], user=q.ru_utime - a, nodes=j["nodes"], obj=j["objective"], bound=j["bound"], status=j["status"])) + "\n")
