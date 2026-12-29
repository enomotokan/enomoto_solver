"""python3 reach.py <出力> <版> <秒> <回数> <問題,..>: mmap_large の切り (off) と入り (on) を 1T・種 1 で交互に回し、ログの行の並び (時刻を除く) が同じかと、
注意: 根の LP の途中で時間切れになる問題 (bohle・kasavu・savsched1) では共通の最後の行が「時間切れ」の行になり、比が 1 になって遅さが見えない。そちらは prog.py を使う。
どの走りにも共通する最後の行に着いた時刻 (python の側で押す) の比を見る。時間切れの大きい問題の速さを比べるため。1 本ずつ"""
import atexit, json, os, re, statistics as st, subprocess, sys, time
O, V, TL, N, PS = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5].split(",")
W = "/home/user/enomoto_solver"; P = "/home/user/es_v/" + V
M = subprocess.run(["git", "-C", W, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip() + "/measuring"
open(M, "w").write(f"pid {os.getpid()}\nwhat reach\n"); atexit.register(lambda: os.path.exists(M) and os.remove(M))
keep = re.compile(r"MIP: (cut round|new incumbent|presolve: rows|root LP|global fixed|the root|presolve again)")
clean = lambda l: re.sub(r"\d+\.\d+ ?s\b|\(\d+\.\d+ ?s?\)|\d+\.\d+ sec\w*", "#", l.rstrip())
for p in PS:
    R = {"off": [], "on": []}
    for i in range(N):
        for a in (("off", "on") if i % 2 == 0 else ("on", "off")):
            e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            e.update(PYTHONPATH=P + "/python", OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_MIP_LOG="1", **({"ENOMOTO_T_MIP_MMAP_MB": "0"} if a == "off" else {}))
            t0 = time.time(); q = subprocess.Popen([sys.executable, P + "/scripts/run_miplib_benchmark.py", "--worker-ours", f"{W}/.miplib_cache/{p}.mps", "--time-limit", TL, "--threads", "1"], env=e, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace", cwd="/")
            L = [(round(time.time() - t0, 2), clean(l)) for l in q.stderr if keep.match(l)]
            _, _, ru = os.wait4(q.pid, 0); q.returncode = 0
            R[a].append((L, ru.ru_maxrss // 1024, ru.ru_stime))
    A = [x for v in R.values() for x in v]; n = min(len(x[0]) for x in A); k = 0
    while k < n and len({x[0][k][1] for x in A}) == 1: k += 1
    T = {a: [x[0][k - 1][0] for x in v] if k else [] for a, v in R.items()}
    d = dict(p=p, common=k, shortest=n, line=A[0][0][k - 1][1][:100] if k else "", t=T, med={a: st.median(t) if t else None for a, t in T.items()}, rss={a: [x[1] for x in v] for a, v in R.items()}, sys={a: [round(x[2], 1) for x in v] for a, v in R.items()})
    d["ratio"] = round(d["med"]["on"] / d["med"]["off"], 4) if k else None
    open(O, "a").write(json.dumps(d, ensure_ascii=False) + "\n"); print(json.dumps(d, ensure_ascii=False), flush=True)
