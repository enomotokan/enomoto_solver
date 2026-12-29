"""python3 mem.py <出力> <スレッド> <秒> <版,...> <問題,...> [回数 1]: 版を順に回して最大 RSS (VmHWM) と、求解の結果を採る (種 1、1 本ずつ、始める版をずらす)。続きから回る"""
import json, os, subprocess, sys, time
O, T, TL, VS, PS = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4].split(","), sys.argv[5].split(","); N = int(sys.argv[6]) if len(sys.argv) > 6 else 1
done = {tuple(json.loads(l)["key"]) for l in open(O)} if os.path.exists(O) else set()
for i in range(N):
    for k, p in enumerate(PS):
        for a in range(len(VS)):
            v = VS[(a + k + i) % len(VS)]; key = [p, int(T), i, v]
            if tuple(key) in done: continue
            P = "/home/user/es_v/" + v
            e = {q: w for q, w in os.environ.items() if not q.startswith("ENOMOTO_")}
            e.update(PYTHONPATH=P + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS=T)
            t0 = time.time(); q = subprocess.Popen([sys.executable, P + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"/home/user/enomoto_solver/.miplib_cache/{p}.mps", "--time-limit", TL, "--threads", T], env=e, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, cwd="/")
            h = 0; tr = []
            while q.poll() is None:
                try: d = dict(l.split(":", 1) for l in open(f"/proc/{q.pid}/status")); x = int(d["VmHWM"].split()[0]) / 1024
                except Exception: break
                if x > h * 1.02 + 5: tr.append((round(time.time() - t0, 1), round(x)))
                h = max(h, x); time.sleep(0.1)
            L = [l for l in q.stdout.read().splitlines() if l.startswith("{")]; r = json.loads(L[-1]) if L else {"status": "crash"}
            open(O, "a").write(json.dumps(dict(key=key, hwm=round(h), trace=tr[-6:], **{z: r.get(z) for z in ("status", "time", "nodes", "objective", "root_bound")})) + "\n")
