"""python3 prog.py <出力> <版> <秒> <回数> <境目 MB,..> <問題,..>: mmap_large の境目 (0 = 切る) ごとに 1T・種 1 で回し、時間切れまでに進んだ仕事
(双対単体法の反復・ticks) と最初の解の時刻・システム時間・最大 RSS を採る。reach.py は「時間切れ」の行どうしを比べてしまう問題があるので、根の LP で
時間切れになる問題はこちらで見る。1 本ずつ、順は回ごとに回す。続きから回る"""
import atexit, json, os, re, statistics as st, subprocess, sys
O, V, TL, N, AS, PS = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5].split(","), sys.argv[6].split(",")
W = "/home/user/enomoto_solver"; P = "/home/user/es_v/" + V
M = subprocess.run(["git", "-C", W, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip() + "/measuring"
open(M, "w").write(f"pid {os.getpid()}\nwhat prog\n"); atexit.register(lambda: os.path.exists(M) and os.remove(M))
R = [json.loads(l) for l in open(O)] if os.path.exists(O) else []; done = {(r["p"], r["mb"], r["i"]) for r in R}
for p in PS:
    for i in range(N):
        for a in AS[i % len(AS):] + AS[:i % len(AS)]:
            if (p, a, i) in done: continue
            e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            e.update(PYTHONPATH=P + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_MMAP_MB=a)
            u0 = os.times(); q = subprocess.run([sys.executable, P + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{W}/.miplib_cache/{p}.mps", "--time-limit", TL, "--threads", "1"], env=e, capture_output=True, text=True, errors="replace", cwd="/"); u1 = os.times()
            d = json.loads(q.stdout.strip().splitlines()[-1]); g = lambda r: (lambda m: float(m[-1]) if m else None)(re.findall(r, q.stderr))
            r = dict(p=p, mb=a, i=i, st=d["status"], obj=d["objective"], bound=d["bound"], nodes=d["nodes"], first=d["first_solution_time"], it=g(r"dual simplex iterations (\d+)"), ticks=g(r"TICKS cpu ([\d.]+)"), rss=g(r"peak rss (\d+)"), sys=round(u1.children_system - u0.children_system, 1))
            R.append(r); open(O, "a").write(json.dumps(r) + "\n"); print(r, flush=True)
    for a in AS:
        X = [r for r in R if r["p"] == p and r["mb"] == a]; print("==", p, a, {k: st.median([r[k] for r in X]) if all(r[k] is not None for r in X) else None for k in ("first", "it", "ticks", "rss", "sys")}, flush=True)
