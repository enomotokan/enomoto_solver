"""根のカットを族ごとに並べる: python3 analysis/gapnow_20261223/fam/fam.py → res.jsonl (続きから)、ログ logs/。1T・種 1・根だけ (ノード 1)。
HiGHS は 1.16.1 の sdist に worse_dual2_20261212/brazil3/hsep.patch を当てた版 (HSEP_PY = その venv の python)。計測用の highspy には触らない。
- nh: サブ MIP などの発見法を切り、再スタートなし (カットだけの界)。no_<族> はその族を切り、only_<族> はその族だけ。base は既定。
- 当方 (版は ../BUILD): def、zh (NO_ZEROHALF=0)、hsel (CUTSEL_HIGHS=1、HiGHS の点数で選ぶ)、long (停滞 40 回・200 周まで)、hsellong (両方)、rowimpl (VB_ROWIMPL=1、行 1 本からの含意の変数上下限)、vbimpl (VB_IMPL=1、プロービングの含意)、rowvb (両方)。
- zha: ZH_ADAPT=1 (zerohalf を伸び ÷ 手間で止める既存の試作)。ZH の 5 問は木まで 120 秒。"""
import atexit, gzip, json, os, re, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; ROOT = D.parents[2]; WT = ROOT.parent / "es_gapnow"
sys.path.insert(0, str(WT / "scripts")); import run_miplib_benchmark as rb  # noqa: E402
PY = os.environ["HSEP_PY"]; TL = 120
if subprocess.run([PY, "-c", "import highspy"], capture_output=True).returncode: sys.exit("改造版の highspy が読み込めない")
P6 = ["neos-595904", "neos-633273", "berlin", "brasil", "neos-5051588-culgoa", "neos2"]
ZP = ["n2seq36f", "comp08-2idx", "neos-850681", "neos-820879", "neos-4359986-taipa"]
FAM = ["impl", "clique", "tab", "path", "modk"]
H = {"base": ("", {}), "nh": ("", {"nh": 1})}
H.update({f"no_{f}": (f, {"nh": 1}) for f in FAM}); H.update({f"only_{f}": (",".join(g for g in FAM + ["msched"] if g != f), {"nh": 1}) for f in ("tab", "path", "modk", "impl")})
Z = {"ENOMOTO_MIP_NO_ZEROHALF": "0"}; S = {"ENOMOTO_MIP_CUTSEL_HIGHS": "1"}; L = {"ENOMOTO_T_MIP_CUT_STALL": "40", "ENOMOTO_T_MIP_CUT_ROUNDS": "200"}
O = {"def": {}, "zh": Z, "hsel": S, "long": L, "hsellong": {**S, **L},
     "rowimpl": {"ENOMOTO_MIP_VB_ROWIMPL": "1"}, "vbimpl": {"ENOMOTO_MIP_VB_IMPL": "1"}, "rowvb": {"ENOMOTO_MIP_VB_ROWIMPL": "1", "ENOMOTO_MIP_VB_IMPL": "1"}}
O["rowlong"] = {**O["rowimpl"], **S, **L}
X = {"intvub": {"ENOMOTO_MIP_INTVUB": "1", "ENOMOTO_MIP_INTVUB_ALL": "1"}, "snf": {"ENOMOTO_MIP_SNFMODK": "c"}, "intsnf": {"ENOMOTO_MIP_INTVUB": "1", "ENOMOTO_MIP_INTVUB_ALL": "1", "ENOMOTO_MIP_SNFMODK": "c"}}
OX = {"neos-5051588-culgoa": X, "neos-633273": {"snf": X["snf"]}}  # 一般整数の変数上下限・mod-k の一般化
CODE = r'''
import highspy, sys
h = highspy.Highs(); s = h.setOptionValue
s("threads", 1); s("time_limit", float(sys.argv[2])); s("random_seed", 1); s("mip_max_nodes", 1)
if sys.argv[3] == "1": s("mip_heuristic_effort", 0.0); s("mip_allow_restart", False); [s("mip_heuristic_run_" + k, False) for k in ("feasibility_jump", "rins", "rens", "root_reduced_cost")]
h.readModel(sys.argv[1]); h.run(); i = h.getInfo()
print("RESULT", i.mip_dual_bound, i.objective_function_value, i.mip_node_count, h.getRunTime(), flush=True)
'''
MARK = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--absolute-git-dir"], capture_output=True, text=True).stdout.strip()) / "measuring"
MARK.write_text(f"pid {os.getpid()}\nwhat gapnow fam\nstart {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
atexit.register(lambda: MARK.exists() and MARK.read_text().startswith(f"pid {os.getpid()}\n") and MARK.unlink())
OUT = D / "res.jsonl"; LOG = D / "logs"; LOG.mkdir(exist_ok=True); FULL = ROOT.parent / "gapnow_fam"; FULL.mkdir(exist_ok=True)
done = {(r["problem"], r["side"], r["arm"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
env0 = {k: v for k, v in os.environ.items() if not k.startswith(("ENOMOTO_", "HIGHS_"))}; env0.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
def add(**r):
    with open(OUT, "a") as f: f.write(json.dumps(r) + "\n")
    print({k: v for k, v in r.items() if k != "rounds"}, flush=True)
def highs(p, mps, arm):
    off, o = H[arm]
    r = subprocess.run([PY, "-c", CODE, str(mps), str(TL), str(o.get("nh", 0))], capture_output=True, text=True, env=dict(env0, HIGHS_SEP_LOG="1", HIGHS_SEP_OFF=off), cwd="/")
    gzip.open(LOG / f"{p}_H_{arm}.log.gz", "wt").write(r.stdout + "\n#### stderr\n" + r.stderr)
    rd = [[float(m[0])] + [int(x) for x in m[1:]] for m in re.findall(r"SEPCNT obj (\S+) impl (\d+) clique (\d+) tab (\d+) path (\d+) modk (\d+) msched \d+ pool (\d+) selected (\d+)", r.stderr)]
    m = re.search(r"RESULT (\S+) (\S+) (\S+) (\S+)", r.stdout)
    add(problem=p, side="H", arm=arm, bound=float(m[1]) if m else None, objective=float(m[2]) if m else None, time=float(m[4]) if m else None, n_rounds=len(rd),
        new={f: sum(x[1 + k] for x in rd) for k, f in enumerate(FAM)}, selected=sum(x[7] for x in rd), rounds=rd[:400])
def ours(p, mps, arm, ex, root):
    e = dict(env0, PYTHONPATH=str(WT / "python"), ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_SEPSTAT="1", **ex)
    if root: e["ENOMOTO_MIP_NODE_LIMIT"] = "1"
    err = FULL / f"{p}_{arm}.err"
    with open(err, "w") as f:
        r = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", "1"], env=e, stdout=subprocess.PIPE, stderr=f, text=True, cwd="/")
    t = err.read_text(errors="replace"); gzip.open(LOG / f"{p}_O_{arm}.log.gz", "wt").write("\n".join(l[:400] for l in t.splitlines() if re.match(r"SEPLEARN root|MIP: (cut round \d+: \d+ cuts|cut loop done|ZH_ADAPT|root LP |cut selection probe)|TRSTAT", l)))
    res = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "crash"})
    loops = re.findall(r"cut loop done: (\d+) cuts added, (\d+) in LP, pool (\d+) cuts .*?obj (\S+) -> (\S+)", t)
    fam = {}
    for rs, k, c, ch, g in re.findall(r"SEPLEARN root restarts (\d+) root (\w+)\s+calls \d+ cands (\d+) chosen (\d+) act1 \d+ gain \S+ \((\S+)%\)", t):
        if rs == "0" and k not in fam and int(c): fam[k] = [int(c), int(ch), float(g)]
    n1 = 0
    for m in re.findall(r"cut round (\d+): \d+ cuts", t):  # 1 回目のループの周の数
        if int(m) < n1: break
        n1 = int(m)
    add(problem=p, side="O", arm=arm, status=res.get("status"), objective=res.get("objective"), bound=res.get("bound"), time=res.get("time"), nodes=res.get("nodes"),
        loops=[[int(a), int(b), int(c), float(x), float(y)] for a, b, c, x, y in loops][:8], fam=fam, n_rounds=n1 + 1, zha=re.findall(r"ZH_ADAPT: (.*)", t)[:3])
only = sys.argv[1:]
for p in P6:
    if only and p not in only: continue
    mps = rb.fetch(p, ROOT / ".miplib_cache")
    for a in H:
        if (p, "H", a) not in done: highs(p, mps, a)
    for a, ex in {**O, **OX.get(p, {})}.items():
        if (p, "O", a) not in done: ours(p, mps, a, ex, True)
for p in ZP:
    if only and p not in only: continue
    mps = rb.fetch(p, ROOT / ".miplib_cache")
    for a, ex in (("def", {}), ("zh", Z), ("zha", {"ENOMOTO_MIP_ZH_ADAPT": "1"})):
        if (p, "O", "t_" + a) not in done: ours(p, mps, "t_" + a, ex, False)
print("all-done")
