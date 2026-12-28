"""python3 rss4.py <問題> <秒> <始め-終わり> [スレッド 4]: 元 (base1)・直し (pidx)・直し + 掃く札 (purge) を順を回しながら走らせ、最大 RSS と時刻ごとの RSS を採る"""
import json, os, subprocess, sys, time
R = "/home/user/enomoto_solver"; p, tl = sys.argv[1:3]; T = sys.argv[4] if len(sys.argv) > 4 else "4"
A = [("base1", "base1", {}), ("pidx", "pidx", {}), ("purge", "pidx", {"ENOMOTO_MIP_PROOFIDX_PURGE": "1"})]
for i in range(*map(int, sys.argv[3].split("-"))):
    for n, v, x in A[i % 3:] + A[:i % 3]:
        env = {**{k: y for k, y in os.environ.items() if not k.startswith("ENOMOTO_")}, "PYTHONPATH": f"/home/user/es_v/{v}/python", "OPENBLAS_NUM_THREADS": "1", "ENOMOTO_T_MIP_SEED": str(i + 1), **x}
        t0 = time.time(); q = subprocess.Popen([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f"{R}/.miplib_cache/{p}.mps", "--time-limit", tl, "--threads", T], env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        S = []; hw = 0
        while q.poll() is None:
            try:
                s = dict(l.split(":", 1) for l in open(f"/proc/{q.pid}/status")); S.append((round(time.time() - t0, 1), int(s["VmRSS"].split()[0]) // 1024)); hw = max(hw, int(s["VmHWM"].split()[0]) // 1024)
            except (KeyError, FileNotFoundError, ProcessLookupError): pass
            time.sleep(0.5)
        r = next(json.loads(l) for l in reversed(q.stdout.read().splitlines()) if l.startswith("{"))
        d = {"p": p, "T": T, "i": i, "arm": n, "hwm": hw, "wall": round(time.time() - t0, 1), "nodes": r.get("nodes"), "obj": r.get("objective"), "st": r.get("status"), "rss": S[::10]}
        print({k: y for k, y in d.items() if k != "rss"}, flush=True); open("rss4.jsonl", "a").write(json.dumps(d) + "\n")
