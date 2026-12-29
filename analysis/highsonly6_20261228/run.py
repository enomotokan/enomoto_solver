"""HiGHS だけが解けた 6 問の並びを変えた比べ (HEAD5 の依頼): python3 run.py 作業木 [--mins=110]。続きから回る → res.jsonl。
4T・600 秒・相対ギャップ 1e-4 (両方)・種 1。並びは元 (当方は REORDER 既定) と q2・q3 (当方は REORDER=0)。先後は組ごとに入れ替える。当方は全部 ENOMOTO_T_COEF_TIGHTEN_EXACT=2 (kumeu の直し)。
そのあと記録で効いたとある腕を同じ並びで 1 走ずつ (X)、最後に、HiGHS の最適解を両方に最初に渡す腕 (sol = 当方、hsol = HiGHS)。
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
a=sys.argv; h=highspy.Highs(); h.setOptionValue("time_limit",600.0); h.setOptionValue("threads",4); h.setOptionValue("mip_rel_gap",1e-4); h.readModel(a[1])
if len(a)>3: s=highspy.HighsSolution(); s.col_value=[float(l) for l in open(a[3])]; s.value_valid=True; print("SETSOL",h.setSolution(s))
t=time.perf_counter(); h.run(); t=time.perf_counter()-t
i=h.getInfo(); s=h.modelStatusToString(h.getModelStatus()).lower(); h.writeSolution(a[2],1)
print("RES "+json.dumps(dict(status="time_limit" if s=="time limit reached" else s,objective=i.objective_function_value,bound=i.mip_dual_bound,nodes=i.mip_node_count,time=t)))'''
X = {"nof": {"ENOMOTO_MIP_TREEEFF": "rpshg"}, "df": {"ENOMOTO_MIP_HO4_ACFIX": "df"}, "allh": {"ENOMOTO_MIP_RESTART_ALL_HEURS": "1"}, "solr": {"ENOMOTO_MIP_CUTNOCAP": "r"}, "r": {"ENOMOTO_MIP_CUTNOCAP": "r"}, "cut": {"ENOMOTO_MIP_RR2UB": "wr"}}
# r・solr の CUTNOCAP は今のコードにない札だった (= ours・sol の回し直し)。c・solc: 根のカットの回数・裏の手間・裏の待ちの上限を外す (止めるのは停滞と根の時間 60 秒)
NC = {"ENOMOTO_T_MIP_CUT_ROUNDS": "1000", "ENOMOTO_T_MIP_BG_DETERM_WORK": "200", "ENOMOTO_MIP_BG_DETERM_WAITCUT": "0"}
X.update(rr={"ENOMOTO_MIP_ROOTRESTART2": "0"}, rrds={"ENOMOTO_MIP_ROOTRESTART2": "0", "ENOMOTO_MIP_DUALSTACK": "1"})  # rr: 根の再スタートの判定を前の形 (固定の割合だけ) に戻す
X.update(c=NC, solc=NC, ds={"ENOMOTO_MIP_DUALSTACK": "1"}, dsc={"ENOMOTO_MIP_DUALSTACK": "1", "ENOMOTO_MIP_RR2UB": "wr"})  # ds: 双対を重ねて固定を増やす試作、dsc: それ + 打ち切り値
X["dfc"] = {"ENOMOTO_MIP_HO4_ACFIX": "df", "ENOMOTO_MIP_RR2UB": "wr"}  # df: 解析的中心の双対で固定、dfc: それ + 打ち切り値
sys.path.insert(0, str(M / "scripts")); from check_flags import check
if bad := set(check((W / "SRC").read_text().strip(), {k for v in X.values() for k in v})[0]) - {"ENOMOTO_MIP_CUTNOCAP"}: sys.exit(f"### この版にない札: {bad}")
# cut: 当方の前処理 (双対の簡約) が渡した最適解 z* を実行不能として落とす 3 問で、解を持っているときの刈り込みの上限だけを渡す
# (目的が整数の satellites2 は z* - 0.5、ほかは z* - 1e-4 |z*| = HiGHS と同じ相対ギャップ)。証明できると status は infeasible になる
CUT = {"satellites2-60-fs": -19.5, "neos-873061": 113.6634249761 * (1 - 1e-4), "s250r10": -0.17178048342316427 * (1 + 1e-4)}
def cols(f):  # HiGHS の解の書き出し (列の表だけ) → (名前, 値) を列の順に
    r = []; h = None
    for l in open(f):
        if l.startswith("Rows"): break
        if h is None:
            if "Primal" in l: h = l.index("Primal") + 6
        elif l.strip(): r.append((l.split()[-1], float(l[:h].split()[-1])))
    return r
def give(p, q):  # 3 並びの HiGHS の解のうち一番良いものを、この並びの列の順に置き直す (目的は 6 問とも最小化)
    b = min((r for r in map(json.loads, open(O)) if r["p"] == p and r["who"] == "highs" and r.get("objective") is not None), key=lambda r: r["objective"])
    v = dict(cols(D / f"sol/{p}_q{b['q']}.sol")); f = TMP / f"{p}_q{q}.x0"; f.write_text("".join(f"{v[n]!r}\n" for n, _ in cols(D / f"sol/{p}_q{q}.sol"))); return str(f)
U = [(p, q, ("ours", "highs") if (i + k) % 2 else ("highs", "ours")) for i, q in enumerate((0, 2, 3)) for k, p in enumerate(P)]  # 並びごとに先後が替わる
U += [(p, q, (x,)) for q in (0, 2, 3) for p, x in (("rd-rplusc-21", "nof"), ("satellites2-60-fs", "df"))]
U += [(p, q, ("sol", "hsol") if i % 2 else ("hsol", "sol")) for i, q in enumerate((0, 2)) for p in P]  # (3) 同じ最適解を最初に渡す
U += [(p, q, ("allh",)) for q in (0, 2) for p in ("s250r10", "nexp-150-20-8-5")]  # 再スタートの後に、前に失敗したヒューリスティクスも回す
U += [(p, q, ("cut",)) for q in (0, 2) for p in CUT] + [("nexp-150-20-8-5", q, ("solr", "r") if q else ("r", "solr")) for q in (0, 2)]
U = [("neos-873061", q, w) for q in (2, 0) for w in (("rr",), ("rrds",))] + [(p, q, w) for q in (0, 2) for p in ("neos-873061", "satellites2-60-fs") for w in (("ds",), ("dsc",))] + [(p, q, w) for q in (0, 2) for p in ("neos-873061", "satellites2-60-fs") for w in (("df",), ("dfc",))] + [("nexp-150-20-8-5", q, ("solc", "c") if q else ("c", "solc")) for q in (0, 2)] + U
U.sort(key=lambda u: not (u[2][0] in ("rr", "rrds", "sol", "hsol", "cut", "solr", "r", "ds", "dsc", "df", "dfc", "c", "solc") and u[0] in P[:3] + P[5:]))  # 再スタートの 4 問の sol・hsol を先に (並び 2 の後に順だけ変えた)
for p, q, ws in U:
    ws = [w for w in ws if (p, q, w) not in done]
    if not ws: continue
    if time.time() - T0 > mins * 60: sys.exit("### 区切り")
    mps = src = M / f".miplib_cache/{p}.mps"
    if q: mps = TMP / f"{p}__q{q}.mps"; mps.exists() or subprocess.run([sys.executable, "-I", str(D.parent / "frac_20261226/permute_mps.py"), str(src), str(mps), str(q)], check=True)
    for w in ws:
        done.add((p, q, w))
        x0 = give(p, q) if w in ("sol", "hsol", "solr", "solc") else ""
        env = {a: b for a, b in os.environ.items() if not a.startswith("ENOMOTO_")}; env["OPENBLAS_NUM_THREADS"] = "1"
        if w not in ("highs", "hsol"):
            if x0: env["ENOMOTO_MIP_START_FILE"] = x0
            if w in ("cut", "dsc", "dfc"): env["ENOMOTO_MIP_CUTOFF"] = repr(CUT[p])
            env.update(X.get(w, {}), ENOMOTO_T_COEF_TIGHTEN_EXACT="2", PYTHONPATH=str(W / "python"), ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1")
            if q: env["ENOMOTO_MIP_REORDER"] = "0"
            cmd = [sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(mps), "600", "4", "1e-4"]
        else: cmd = [sys.executable, "-c", H, str(mps), str(TMP / "hsol.sol" if w == "hsol" else D / f"sol/{p}_q{q}.sol")] + [x0] * bool(x0)
        t = time.time()
        try: x = subprocess.run(cmd, cwd="/", env=env, capture_output=True, text=True, timeout=900); rc, out, err = x.returncode, x.stdout, x.stderr
        except subprocess.TimeoutExpired as e: rc, out, err = "killed", *((b or b"").decode() for b in (e.stdout, e.stderr))
        with gzip.open(D / f"logs/{p}_q{q}_{w}.log.gz", "wt") as f: f.write(out + "\n" + err)
        L = [l[l.index("{"):] for l in out.splitlines() if l.startswith(("RES {", "{"))]; r = json.loads(L[-1]) if L else dict(status="crash", rc=rc)
        r = dict(p=p, q=q, who=w, **r, src=(W / "SRC").read_text().strip(), wall=round(time.time() - t, 1), at=time.strftime("%m-%d %H:%M")); open(O, "a").write(json.dumps(r) + "\n"); print(r, flush=True)
print("### 済み")
