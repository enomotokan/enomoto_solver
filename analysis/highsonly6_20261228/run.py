"""HiGHS だけが解けた 6 問の並びを変えた比べ (HEAD5 の依頼): python3 run.py 作業木 [--mins=110]。続きから回る → res.jsonl。
4T・600 秒・相対ギャップ 1e-4 (両方)・種 1。並びは元 (当方は REORDER 既定) と q2・q3 (当方は REORDER=0)。先後は組ごとに入れ替える。当方は全部 ENOMOTO_T_COEF_TIGHTEN_EXACT=2 (kumeu の直し)。
最後に、記録で効いたとある腕を同じ並びで 1 走ずつ (X)。
どちらもログを残し (logs/)、HiGHS の解は sol/ に書く。計測中の印 .git/measuring を置く。"""
import atexit, gzip, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; M = D.parents[1]; W = Path(sys.argv[1]).resolve(); O = D / "res.jsonl"; TMP = Path(os.environ.get("PERMDIR", "/tmp/claude-0/s/453630643649/scratchpad/perm6")); TMP.mkdir(exist_ok=True)
mins = float(next((a[7:] for a in sys.argv if a.startswith("--mins=")), 110)); T0 = time.time()
P = "nexp-150-20-8-5 satellites2-60-fs neos-873061 brazil3 rd-rplusc-21 s250r10".split()
for d in ("logs", "sol"): (D / d).mkdir(exist_ok=True)
done = {(r["p"], r["q"], r["who"]) for r in map(json.loads, open(O))} if O.exists() else set()
MARK = M / ".git/measuring"
if MARK.exists(): sys.exit("ほかの計測中: " + MARK.read_text())
MARK.write_text(f"pid {os.getpid()}\nwhat highsonly6\n"); atexit.register(lambda: MARK.unlink(missing_ok=True))
H = '''import sys,time,json,highspy
a=sys.argv; h=highspy.Highs(); h.setOptionValue("time_limit",600.0); h.setOptionValue("threads",4); h.setOptionValue("mip_rel_gap",1e-4); h.readModel(a[1]); t=time.perf_counter(); h.run(); t=time.perf_counter()-t
i=h.getInfo(); s=h.modelStatusToString(h.getModelStatus()).lower(); h.writeSolution(a[2],1)
print("RES "+json.dumps(dict(status="time_limit" if s=="time limit reached" else s,objective=i.objective_function_value,bound=i.mip_dual_bound,nodes=i.mip_node_count,time=t)))'''
X = {"nof": {"ENOMOTO_MIP_TREEEFF": "rpshg"}, "acd": {"ENOMOTO_MIP_HO4_ACFIX": "acd"}}
U = [(p, q, ("ours", "highs") if (i + k) % 2 else ("highs", "ours")) for i, q in enumerate((0, 2, 3)) for k, p in enumerate(P)]  # 並びごとに先後が替わる
U += [(p, q, (x,)) for q in (0, 2, 3) for p, x in (("rd-rplusc-21", "nof"), ("satellites2-60-fs", "acd"))]
for p, q, ws in U:
    ws = [w for w in ws if (p, q, w) not in done]
    if not ws: continue
    if time.time() - T0 > mins * 60: sys.exit("### 区切り")
    mps = src = M / f".miplib_cache/{p}.mps"
    if q: mps = TMP / f"{p}__q{q}.mps"; mps.exists() or subprocess.run([sys.executable, "-I", str(D.parent / "frac_20261226/permute_mps.py"), str(src), str(mps), str(q)], check=True)
    for w in ws:
        env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}; env["OPENBLAS_NUM_THREADS"] = "1"
        if w != "highs":
            env.update(X.get(w, {}), ENOMOTO_T_COEF_TIGHTEN_EXACT="2", PYTHONPATH=str(W / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
            if q: env["ENOMOTO_MIP_REORDER"] = "0"
            cmd = [sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(mps), "600", "4", "1e-4"]
        else: cmd = [sys.executable, "-c", H, str(mps), str(D / f"sol/{p}_q{q}.sol")]
        t = time.time()
        try: x = subprocess.run(cmd, cwd="/", env=env, capture_output=True, text=True, timeout=900); rc, out, err = x.returncode, x.stdout, x.stderr
        except subprocess.TimeoutExpired as e: rc, out, err = "killed", *((b or b"").decode() for b in (e.stdout, e.stderr))
        with gzip.open(D / f"logs/{p}_q{q}_{w}.log.gz", "wt") as f: f.write(out + "\n" + err)
        L = [l[l.index("{"):] for l in out.splitlines() if l.startswith(("RES {", "{"))]; r = json.loads(L[-1]) if L else dict(status="crash", rc=rc)
        r = dict(p=p, q=q, who=w, **r, src=(W / "SRC").read_text().strip(), wall=round(time.time() - t, 1), at=time.strftime("%m-%d %H:%M")); open(O, "a").write(json.dumps(r) + "\n"); print(r, flush=True)
print("### 済み")
