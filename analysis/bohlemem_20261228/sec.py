"""python3 sec.py <出力> <T> <秒> <回数> <腕,..> <問題,..>: glibc の境目の腕 (def / 128k / 1m / <k>mt = 境目 k MB と、返す境目をその 2 倍 (glibc の動く決め方と同じ比)、on / off = mmap_large の入り切り) を 1 問ずつ続けて交互に回し、秒・CPU 秒 (user, sys)・ページ割り当ての回数・最大 RSS を採る。
腕の順は回ごとに回す。1 本ずつ (並べない)。計測中の印 <git dir>/measuring を置く。続きから回る。版は V (既定 m34)"""
import atexit, json, os, signal, subprocess, sys, time
O, T, TL, N = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]); A, PS = sys.argv[5].split(","), sys.argv[6].split(",")
W = "/home/user/enomoto_solver"; P = "/home/user/es_v/" + os.environ.get("V", "m34")
E = {"def": {}, "on": {}, "off": {"ENOMOTO_T_MIP_MMAP_MB": "0"}, "128k": {"MALLOC_MMAP_THRESHOLD_": "131072"}, "1m": {"MALLOC_MMAP_THRESHOLD_": "1048576"}, **{f"{k}mt": {"MALLOC_MMAP_THRESHOLD_": str(k << 20), "MALLOC_TRIM_THRESHOLD_": str(k << 21)} for k in (1, 4, 8, 16)}}
M = subprocess.run(["git", "-C", W, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip() + "/measuring"
open(M, "w").write(f"pid {os.getpid()}\nwhat sec {os.path.basename(O)}\n"); atexit.register(lambda: os.path.exists(M) and os.remove(M)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
done = {(r["p"], r["arm"], r["i"], r["T"]) for r in map(json.loads, open(O))} if os.path.exists(O) else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(PYTHONPATH=P + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS=T)
for i in range(N):
    for p in PS:
        for a in A[i % len(A):] + A[:i % len(A)]:
            if (p, a, i, T) in done: continue
            t0 = time.time(); q = subprocess.Popen([sys.executable, P + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{W}/.miplib_cache/{p}.mps", "--time-limit", TL, "--threads", T], env={**env0, **E[a]}, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, cwd="/")
            out = q.stdout.read(); _, st, ru = os.wait4(q.pid, 0); q.returncode = st
            d = next((json.loads(l) for l in reversed(out.splitlines()) if l.startswith("{")), {})
            r = dict(p=p, arm=a, i=i, T=T, status=d.get("status"), nodes=d.get("nodes"), obj=d.get("objective"), wall=round(time.time() - t0, 3), user=round(ru.ru_utime, 3), sys=round(ru.ru_stime, 3), flt=ru.ru_minflt, rss=ru.ru_maxrss // 1024)
            open(O, "a").write(json.dumps(r) + "\n"); print(r, flush=True)
