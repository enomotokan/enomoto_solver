"""physiciansched6-2 を 既定 / 動かない 3 ラウンドで止める (GAP2_FLAT=3) / HiGHS の順に、種 1〜3 を続けて測る (1T)。使い方: phys_ab.py <版の木> <出力> <回数>"""
import subprocess, json, os, sys, re, gzip
W, out, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
for k in range(n):
    for s in "123":
        arms = [("def", {}), ("flat3", {"ENOMOTO_MIP_GAP2_FLAT": "3"}), ("highs", {})]
        for v, x in arms[k % 3:] + arms[:k % 3]:
            e = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}
            e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED=s, PYTHONPATH=W + "/python", **x)
            if v == "highs": e["ENOMOTO_BENCH_HIGHS_OPT"] = "random_seed=" + s
            elif k == 0: e.update(ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_DEBUG_CUTEXIT="1")
            r = subprocess.run(["python3", W + "/scripts/run_miplib_benchmark.py", "--worker-" + ("highs" if v == "highs" else "ours"), "/home/user/enomoto_solver/.miplib_cache/physiciansched6-2.mps", "--time-limit", "300", "--threads", "1"], env=e, cwd="/", capture_output=True, text=True)
            if k == 0 and v != "highs": gzip.open(f"logs/phys_{v}_s{s}.log.gz", "wt").write(r.stderr)
            j = json.loads([l for l in r.stdout.splitlines() if l.startswith("{")][-1])
            open(out, "a").write(json.dumps(dict(k=k, s=s, v=v, time=j["time"], nodes=j.get("nodes"), obj=j["objective"], status=j["status"])) + "\n")
