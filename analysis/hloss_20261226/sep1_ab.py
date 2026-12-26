"""比べの 1 ラウンド目の分離の使い回し (CUTSEL_PROBE_SEP1) の切・入を同じビルドで交互に測る。使い方: sep1_ab.py <版の木> <出力> <回数> <問題...>"""
import subprocess, json, os, sys, resource
W, out, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
for p in sys.argv[4:]:
    for k in range(n):
        for v in (("hf", "hd") if k % 2 == 0 else ("hd", "hf")):
            e = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
            e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", PYTHONPATH=W + "/python")
            e["ENOMOTO_MIP_CUTSEL_PROBE_SEP1"] = "1" if v == "hd" else "0"
            a = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
            r = subprocess.run(["python3", W + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"/home/user/enomoto_solver/.miplib_cache/{p}.mps", "--time-limit", "300", "--threads", "1"], env=e, cwd="/", capture_output=True, text=True).stdout
            u = resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime - a
            j = json.loads([l for l in r.splitlines() if l.startswith("{")][-1])
            open(out, "a").write(json.dumps(dict(p=p, k=k, v=v, time=j["time"], user=u, nodes=j["nodes"], obj=j["objective"], bound=j["bound"], status=j["status"])) + "\n")
