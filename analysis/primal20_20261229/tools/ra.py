"""13 節 (a): ROOTALNS。ra.py run | tab。1 組 = 既定 → 試作 → 既定 の順に 4T・300 秒 (済んだ走は飛ばす)"""
import glob, json, math, os, re, statistics as st, subprocess, sys
H = "/home/user/enomoto_solver"; R = "/home/user/p20"; O = R + "/ra"; PY = "/home/user/venv_h/bin/python"; M = H + "/.git/measuring"
P3 = ["sing326", "rail01", "neos-3216931-puriri"]
P = P3 + """tbfp-network neos-3656078-kumeu thor50dday neos-873061 neos-5107597-kakapo satellites2-40 satellites2-60-fs nexp-150-20-8-5 momentum1 splice1k1
neos-4647030-tutaki lotsize rococoB10-011000 neos-5188808-nattai supportcase26 sorrell3 germanrr rmatr200-p5 b1c1s1 var-smallemery-m6j6 co-100""".split()
SEEDS, ARMS = (31, 32), ("d1", "on", "d2")
def mps(p):
    for d in (R + "/mps", R + "/mu", R + "/dl_ra", R + "/dl_sw", R + "/dl_ist", H + "/.miplib_cache"):
        g = sorted(glob.glob(f"{d}/{p}.mps*"))
        if g: return g[0]
    raise SystemExit("なし " + p)
def one(p, s, a, w):
    f = f"{O}/{p}_s{s}_{a}"
    if os.path.exists(f + ".json"): return
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LOG="1")
    if a == "on": e["ENOMOTO_MIP_ROOTALNS"] = "1"
    try: r = subprocess.run([PY, H + "/analysis/verdiff_20261231/tools/w.py", w, mps(p), "300", "4"], env=e, capture_output=True, text=True, timeout=900, cwd="/")
    except subprocess.TimeoutExpired: q, log = dict(err="壁 900 秒"), ""
    else:
        L = r.stdout.strip().splitlines(); log = r.stderr
        q = json.loads(L[-1]) if r.returncode == 0 and L else dict(err=f"rc {r.returncode} " + r.stderr[-300:])
    open(f + ".log", "w").write(log)
    m = re.search(r"tree search with 4 threads \(([\d.]+)s\)", log); q["tree"] = float(m[1]) if m else None
    json.dump(q, open(f + ".json", "w")); print(p, s, a, json.dumps(q), flush=True)
def run(w):
    os.makedirs(O, exist_ok=True); open(M, "w").write(f"pid {os.getpid()}\nwhat primal20 ra\n")
    try:
        for s in SEEDS:
            for p in P:
                for a in ARMS:
                    if os.path.exists(O + "/STOP"): return
                    one(p, s, a, w)
    finally: os.path.exists(M) and os.unlink(M)
def judge(d1, on, d2, up):
    """値は小さいほど良い形に直して比べる。up なら大きいほど良い (下界)"""
    k = -1 if up else 1; v = [None if x is None else k * x for x in (d1, on, d2)]; a, o, b = v
    if a is None and b is None: return "引" if o is None else "良"
    if a is None or b is None: return "引"
    if o is None: return "悪"
    w = abs(a - b); t = 1e-9 * max(1, abs(a), abs(b)); return "良" if o < min(a, b) - w - t else "悪" if o > max(a, b) + w + t else "引"
def tab():
    rows, rat = [], []
    for p in P:
        for s in SEEDS:
            try: q = [json.load(open(f"{O}/{p}_s{s}_{a}.json")) for a in ARMS]
            except FileNotFoundError: continue
            mx = -1 if any(x.get("obj") is not None and x.get("bound") is not None and x["bound"] > x["obj"] + 1e-6 * max(1, abs(x["obj"])) for x in q) else 1
            z = [None if x.get("obj") is None else mx * x["obj"] for x in q]; b = [None if x.get("bound") is None else mx * x["bound"] for x in q]
            T = [x.get("tree") or x.get("time") or 300 for x in q]; r = T[1] / math.sqrt(T[0] * T[2]); rat.append((p, r))
            log = open(f"{O}/{p}_s{s}_on.log").read(); m = re.search(r"ROOTALNS: stop at the end of the root: (\d+) calls, (\d+) improved, held ([\d.]+)s", log)
            c = (sum("ROOTALNS: " in l and " -> " in l and "held" in l for l in log.splitlines()), m and m[2]); rows.append((p, s, judge(*z, False), judge(*b, True)))
            print(p, s, "解", rows[-1][2], [x.get("obj") for x in q], "下界", rows[-1][3], [x.get("bound") for x in q], "木", [round(t, 1) for t in T], f"{r:.3f}", "回/改善", c, [x["err"][:60] for x in q if "err" in x], [x.get("status") for x in q])
    for n, S in (("全部", P), ("3 問を除く", P[3:])):
        c = lambda i, v: sum(r[i] == v for r in rows if r[0] in S); g = [math.log(r) for p, r in rat if p in S]
        if g: print(n, "組", len(g), "解 良", c(2, "良"), "悪", c(2, "悪"), "引", c(2, "引"), "| 下界 良", c(3, "良"), "悪", c(3, "悪"), f"| 木の始まりの比 {math.exp(st.mean(g)):.3f}")
run(sys.argv[2]) if sys.argv[1] == "run" else tab()
