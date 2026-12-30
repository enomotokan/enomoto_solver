"""boundlose の計測: python3 run.py 作業表.json 出力.jsonl [並列の数=3] (続きから)。作業 = {"p": 問題, "q": 並べ替えの種 (0 は元), "s": "ours"|"highs", "arm": 名札, "env": {..} (当方), "opt": {..} (HiGHS), "tl": 秒, "hp": 1 なら診断版の HiGHS (置き場は環境変数 BL_HP), "mps": 別のファイル, "th": スレッドの数 (既定 1)}。
同じ (p, q) の作業は同じ働き手が続けて回す。1T・種 1・相対ギャップ 1e-4。当方の並べ替えは ENOMOTO_MIP_REORDER=0。ログは logs/<p>_q<q>_<arm>.log.gz に全部。
ソルバーは BL_SRC (既定はこの作業木) の python/ から読む (写しを使うときは版を BL_VER で渡す)。計測中の印 <git dir>/measuring を置く。"""
import atexit, gzip, json, os, queue, subprocess, sys, threading, time
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]; sys.path.insert(0, str(WT / "scripts"))
W = '''import json,sys,time
who,mps,tl,opt=sys.argv[1],sys.argv[2],float(sys.argv[3]),json.loads(sys.argv[4])
if who=="highs":
    import highspy
    h=highspy.Highs(); h.setOptionValue("time_limit",tl); h.setOptionValue("threads",int(sys.argv[5])); h.setOptionValue("mip_rel_gap",1e-4)
    for k,v in opt.items():
        if h.setOptionValue(k,v)!=highspy.HighsStatus.kOk: sys.exit("option "+k)
    h.readModel(mps); t=time.time(); h.run(); t=time.time()-t; i=h.getInfo()
    r=dict(status=h.modelStatusToString(h.getModelStatus()),objective=i.objective_function_value,bound=i.mip_dual_bound,nodes=i.mip_node_count,time=t)
else:
    from pathlib import Path
    from enomoto_solver import benchmark_highs as bh
    m,_,_,_=bh._read_our_model(Path(mps)); t=time.time(); q=m.solve(None,False,tl,1e-4,None,int(sys.argv[5])); t=time.time()-t
    r=dict(status=q["status"],objective=q["objective"],bound=q["best_bound"],nodes=q["nodes"],time=t)
print("\\nRESULT "+json.dumps(r),flush=True)
'''
if __name__ == "__main__":
    import run_miplib_benchmark as rb
    jobs = json.load(open(sys.argv[1])); OUT = Path(sys.argv[2]); NP = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    SRC = Path(os.environ.get("BL_SRC", WT)); CA = WT / ".miplib_cache"; LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)
    ver = os.environ.get("BL_VER") or subprocess.run(["git", "-C", str(SRC), "log", "-1", "--format=%h", "--", "src"], capture_output=True, text=True).stdout.strip()
    MARK = Path(subprocess.run(["git", "-C", str(WT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
    MARK.write_text(f"pid {os.getpid()}\nwhat boundlose\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
    key = lambda j: (j["p"], j["q"], j["arm"])  # noqa: E731
    done = {key(json.loads(l)) for l in open(OUT)} if OUT.exists() else set(); G = {}
    for j in jobs:
        if key(j) not in done: G.setdefault((j["p"], j["q"]), []).append(j)
    for p, q in G:
        m = rb.fetch(p, CA); d = CA / f"{p}__q{q}.mps"
        if q and not d.exists(): subprocess.run([sys.executable, "-I", str(WT / "analysis/frac_20261226/permute_mps.py"), str(m), str(d), str(q)], check=True)
    Q = queue.Queue(); [Q.put(g) for g in G.values()]; lock = threading.Lock()
    def work():
        while True:
            try: g = Q.get_nowait()
            except queue.Empty: return
            for j in g:
                p, q = j["p"], j["q"]; mps = j.get("mps") or CA / (f"{p}__q{q}.mps" if q else f"{p}.mps")
                env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=str(SRC / "python"))
                if j["s"] == "ours": env.update(ENOMOTO_MIP_LOG="1", **{"ENOMOTO_T_MIP_SEED": "1", **({"ENOMOTO_MIP_REORDER": "0"} if q else {}), **j.get("env", {})})
                elif j.get("hp"): env.update(PYTHONPATH=os.environ["BL_HP"], **j.get("env", {}))  # 診断版の HiGHS (highs_sep.patch + highs_dump.patch)
                f = LOGS / f"{p}_q{q}_{j['arm']}.log.gz"
                try: r = subprocess.run([sys.executable, "-c", W, j["s"], str(mps), str(j["tl"]), json.dumps(j.get("opt", {})), str(j.get("th", 1))], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=j["tl"] * 2 + 200); t = r.stdout.decode(errors="replace")
                except subprocess.TimeoutExpired as e: t = (e.stdout or b"").decode(errors="replace")
                with gzip.open(f, "wt") as z: z.write(t)
                x = next((json.loads(l[7:]) for l in t.splitlines()[::-1] if l.startswith("RESULT ")), {"status": "crash"})
                with lock, open(OUT, "a") as o: o.write(json.dumps({**j, **{k: str(v) if isinstance(v, float) and abs(v) == float("inf") else v for k, v in x.items()}, "ver": ver}) + "\n")
    T = [threading.Thread(target=work) for _ in range(NP)]; [t.start() for t in T]; [t.join() for t in T]
