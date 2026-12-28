"""1T と 4T を同じ台で交互に回す (直列): python3 run.py <版> <出力 jsonl> <種,..> <スレッド,..> <問題,..> [上限秒] (環境変数 P4_ENV="名=値 ..." で求解に足し、P4_LOGS でログの場所を分ける)
- 1 回ごとに、結果・ログ (ENOMOTO_MIP_LOG=1・ENOMOTO_PROF_TREE_PAR=1、数えるだけで解き方は変えない)・スレッドごとの CPU 秒 (0.5 秒おき、/proc) を残す。
- 種を外側、問題を内側に回し、問題ごとに 1T と 4T の順を入れ替える。続きから回れる。ログと CPU の列は <出力の場所>/logs/ (コミットしない)。"""
import gzip, json, os, subprocess, sys, threading, time
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
V, O, SEEDS, THS, PS = sys.argv[1], sys.argv[2], sys.argv[3].split(","), sys.argv[4].split(","), sys.argv[5].split(",")
TL = sys.argv[6] if len(sys.argv) > 6 else "600"; L = os.path.join(os.path.dirname(os.path.abspath(O)), os.environ.get("P4_LOGS", "logs")); os.makedirs(L, exist_ok=True)
done = {(r["p"], r["th"], r["seed"]) for r in map(json.loads, open(O))} if os.path.exists(O) else set()
HZ = os.sysconf("SC_CLK_TCK")
def cpus(pid):
    d = {}  # スレッドごと。"P" はプロセス全体 (終わったスレッドの分も入る)
    try:
        v = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split(); d["P"] = (int(v[11]) + int(v[12])) / HZ
        for t in os.listdir(f"/proc/{pid}/task"):
            try: v = open(f"/proc/{pid}/task/{t}/stat").read().rsplit(")", 1)[1].split(); d[t] = (int(v[11]) + int(v[12])) / HZ
            except OSError: pass
    except OSError: pass
    return d
def one(p, th, sd):
    f = next(x for x in (f"{R}/.miplib_cache/{p}.mps", f"/home/user/miplib_dl/{p}.mps") if os.path.exists(x))
    env = {k: x for k, x in os.environ.items() if not k.startswith("ENOMOTO_")}
    env.update(OPENBLAS_NUM_THREADS="1", PYTHONHASHSEED="0", PYTHONPATH=f"/home/user/es_ab/{V}/python", ENOMOTO_T_MIP_SEED=sd, ENOMOTO_MIP_THREADS=th, ENOMOTO_MIP_LOG="1", ENOMOTO_PROF_TREE_PAR="1", **dict(x.split("=") for x in os.environ.get("P4_ENV", "").split()))
    t0 = time.time(); q = subprocess.Popen([sys.executable, f"{R}/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", TL, "--threads", th], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd="/")
    log, out = [], []
    def rd():
        for l in q.stderr: log.append(f"{time.time() - t0:8.2f} {l}")
    a = threading.Thread(target=rd); b = threading.Thread(target=lambda: out.append(q.stdout.read())); a.start(); b.start()
    S = []; rss = 0
    while q.poll() is None:
        S.append([round(time.time() - t0, 2), {k: round(v, 2) for k, v in cpus(q.pid).items()}]); time.sleep(0.5)
        if time.time() - t0 > float(TL) * 1.5 + 60: q.kill()
    a.join(); b.join()
    k = f"{L}/{p}_t{th}_s{sd}"
    gzip.open(k + ".log.gz", "wt").writelines(log); json.dump(S, gzip.open(k + ".cpu.gz", "wt"))
    d = next((json.loads(l) for l in reversed((out or [""])[0].splitlines()) if l.startswith("{")), {"status": "crash", "rc": q.returncode})
    d.pop("trace", None)
    with open(O, "a") as g: g.write(json.dumps(dict(p=p, th=th, seed=sd, ver=V, tl=TL, wall=round(time.time() - t0, 1), at=time.strftime("%m-%d %H:%M:%S"), result=d)) + "\n")
    print(p, th, sd, d.get("status"), d.get("time"), d.get("nodes"), flush=True)
for si, sd in enumerate(SEEDS):
    for i, p in enumerate(PS):
        for th in (THS if (si + i) % 2 == 0 else THS[::-1]):
            if (p, th, sd) not in done: one(p, th, sd)
print("RUNDONE")
