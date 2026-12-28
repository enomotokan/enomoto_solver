"""札の入り切りを交互に比べる (直列): python3 ab.py <版> <出力 jsonl> <"名=値 ..."> <問題,..> <並び 0,1,2> <回の並び 例 ABBA> <スレッド> <上限秒> [種]
A = 既定、B = 札あり。並び 0 は元、1・2 は ../frac_20261226/permute_mps.py の行・列の並べ替え。続きから回る。計測中の印を置く。まとめは absum.py"""
import atexit, json, os, re, subprocess, sys, time
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
V, O, EV, PS, QS, ORD, TH, TL = sys.argv[1:9]; SD = sys.argv[9] if len(sys.argv) > 9 else "1"
M = R + "/.git/measuring"; open(M, "w").write(f"pid {os.getpid()}\nwhat par4 ab\nstart {time.strftime('%F %T')}\n"); atexit.register(lambda: os.path.exists(M) and os.remove(M))
done = {(r["p"], r["q"], r["i"], r["sd"]) for r in map(json.loads, open(O))} if os.path.exists(O) else set()
def path(p, q):
    f = next(x for x in (f"{R}/.miplib_cache/{p}.mps", f"/home/user/miplib_dl/{p}.mps") if os.path.exists(x))
    if q == "0": return f
    m = f"/home/user/miplib_perm/q/{p}_q{q}.mps"
    if not os.path.exists(m): subprocess.run([sys.executable, "-I", f"{R}/analysis/frac_20261226/permute_mps.py", f, m, q], check=True)
    return m
for q in QS.split(","):
    for n, p in enumerate(PS.split(",")):
        f = path(p, q)
        for i, a in enumerate(ORD if n % 2 == 0 else ORD.translate(str.maketrans("AB", "BA"))):
            if (p, q, i, SD) in done: continue
            env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=f"/home/user/es_ab/{V}/python", ENOMOTO_T_MIP_SEED=SD, ENOMOTO_MIP_THREADS=TH, ENOMOTO_MIP_LOG="1")
            if q != "0": env["ENOMOTO_MIP_REORDER"] = "0"  # 既定の h は q1・q2 を同じ並びへ戻し、標本が独立でなくなる
            if a == "B": env.update(x.split("=", 1) for x in EV.split())
            z = subprocess.run([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", TL, "--threads", TH], env=env, capture_output=True, text=True, cwd="/")
            d = next((json.loads(l) for l in reversed(z.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
            P = re.findall(r"MIP: PRELCG P: .*?(\d+) fixed, (\d+) bounds tightened, (\d+) pairs, (\d+) equivalences, (\d+) implied bounds \(([\d.]+)s", z.stderr)
            r = dict(p=p, q=q, i=i, sd=SD, arm=a, st=d["status"], z=d.get("objective"), b=d.get("bound"), t=d.get("time"), n=d.get("nodes"), prb=round(sum(float(x[-1]) for x in P), 2), fix=sum(int(x[0]) for x in P), first=P[0][:5] if P else None,
                     tr=[[float(g[0]), g[1] == "true", float(g[2])] for g in re.findall(r"MIP: TREEROOT .*?\(([\d.]+)s\) hit (\w+); .*?\(([\d.]+)s\)", z.stderr)])  # 従の根の LP: [基底なしの秒, 打ち切ったか, 主の基底からの秒] (札ありの側だけ印字)
            open(O, "a").write(json.dumps(r) + "\n"); print(p, q, a, r["st"], r["t"], r["prb"], flush=True)
