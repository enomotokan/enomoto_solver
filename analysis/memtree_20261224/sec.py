"""秒の比べ (直列・交互)。python3 sec.py <出力 jsonl> <base,new> <回数> <問題:ノードの上限,…> [スレッド 1]
順は A B B A A B …。計測中の印 <git dir>/measuring を置く。最大 RSS も残す。終わりに中央値と、組ごとの比の中央値を出す。"""
import atexit, json, os, statistics as st, subprocess, sys, time
from pathlib import Path
WT = Path(__file__).resolve().parents[2]; AB = Path("/home/user/es_ab")
OUT, ARMS, N = Path(sys.argv[1]), sys.argv[2].split(","), int(sys.argv[3]); TH = sys.argv[5] if len(sys.argv) > 5 else "1"
M = WT / ".git" / "measuring"; M.write_text(f"pid {os.getpid()}\nwhat memtree sec\nstart {time.strftime('%F %T')}\n"); atexit.register(lambda: M.unlink(missing_ok=True))
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env0.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", ENOMOTO_T_MIP_SEED="1")
for q in sys.argv[4].split(","):
    p, nl = q.split(":"); g = {a: [] for a in ARMS}; rss = {a: [] for a in ARMS}
    for i in range(N):
        for a in (ARMS if i % 2 == 0 else ARMS[::-1]):
            env = dict(env0, PYTHONPATH=str(AB / a / "python"), **({"ENOMOTO_MIP_NODE_LIMIT": nl} if nl != "0" else {}))
            pr = subprocess.run(["/usr/bin/env", "python3", "-c", "import resource,subprocess,sys;r=subprocess.run(sys.argv[1:]);print('RSS',resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)",
                                 sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / f".miplib_cache/{p}.mps"), "--time-limit", "600", "--threads", TH], env=env, capture_output=True, text=True, cwd="/")
            L = pr.stdout.splitlines(); r = json.loads(next(l for l in reversed(L) if l.startswith("{"))); m = int(next(l for l in L if l.startswith("RSS")).split()[1]) / 1024
            g[a].append(r["time"]); rss[a].append(m)
            with open(OUT, "a") as f: f.write(json.dumps({"problem": p, "arm": a, "i": i, "threads": TH, "nl": nl, "time": r["time"], "nodes": r["nodes"], "rss_mb": round(m, 1)}) + "\n")
    A, B = ARMS[0], ARMS[-1]
    print(f"{p:22s} 秒の中央値 {st.median(g[A]):.2f} → {st.median(g[B]):.2f}  組ごとの比の中央値 {st.median(b/a for a, b in zip(g[A], g[B])):.3f} (範囲 {min(b/a for a, b in zip(g[A], g[B])):.3f}〜{max(b/a for a, b in zip(g[A], g[B])):.3f})  RSS {st.median(rss[A]):.0f} → {st.median(rss[B]):.0f} MB", flush=True)
