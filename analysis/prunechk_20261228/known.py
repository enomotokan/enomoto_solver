"""既知の誤答の例 (tests/data/lp_bugs、正しい値は src/simplex/lpcheck.rs の試験から) を、直しの札を切った状態で解き、
守り ENOMOTO_MIP_PRUNECHK だけで正しくなるかを数える: python3 known.py 腕の場所 tip|r039 出力.jsonl [スレッド数 ...]
tip: 札を 1 つずつ 0 にする (環境変数 FLAGS のファイルの一覧、なければ試験の注釈にある札)。r039: 0.3.9 の直しの札をまとめて切る (0.3.8 相当) のと、1 つずつ切る。どちらも札なしも走らせる。SHARD=i/k で分けて回す"""
import json, math, os, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D = ROOT + "/tests/data/lp_bugs/"
R039 = "COEF_TIGHTEN_EXACT CUT_NOISE_FIN DUALEQ_INTROW FORCEQ_EXACT LB_TINY_CAP MIP_LEAF_RECHECK MIP_PRBLAST_SCOPE MIP_TAB_CUT_AMP NORMROW_ULP SMALL_TERM_ALL SMALL_TERM_RELAX".split()


def solve(name):
    from enomoto_solver import Model
    L = open(D + name + ".txt").read().splitlines()
    n, m = map(int, L[0].split())
    M = Model(); xs = []; c = []
    for l in L[1:n + 1]:
        t = l.split(); it = "i" in t[3:]
        xs.append(M.add_variable(int if it else float, float(t[0]), float(t[1]))); c.append(float(t[2]))
    for l in L[n + 1:n + 1 + m]:
        t = l.split(); lo, up, k = float(t[0]), float(t[1]), int(t[2])
        e = sum(float(t[4 + 2 * q]) * xs[int(t[3 + 2 * q])] for q in range(k))
        if lo == up: M.add_constraint(e == lo)
        else:
            if math.isfinite(lo): M.add_constraint(e >= lo)
            if math.isfinite(up): M.add_constraint(e <= up)
    M.set_objective(sum(a * x for a, x in zip(c, xs)))
    s = M.solve(mip_rel_gap=1e-9, time_limit=60, threads=int(os.environ["ENOMOTO_MIP_THREADS"]))
    print("@@", json.dumps([str(s.status), s.objective]))


def cases():
    """[(名, 正しい値, 札の組)]"""
    s = open(ROOT + "/src/simplex/lpcheck.rs").read(); out = []
    s = s[s.index("wide_mip_30") - 3000:]
    for f in re.split(r"(?m)^    #\[test\]", s):
        body = re.findall(r'\("([a-z]+_mip_\w+)", (-?[0-9.]+)\)', f)
        out.append((f, [(a, float(b)) for a, b in body]))
    res = []
    for i, (f, b) in enumerate(out):
        doc = out[i - 1][0][out[i - 1][0].rfind("\n    }\n"):] if i else ""
        fl = sorted(set(re.findall(r"ENOMOTO_[A-Z0-9_]+", doc + f)) - {"ENOMOTO_MIP_THREADS"})
        res += [(a, z, fl) for a, z in b]
    return res


def run(arm, name, thr, env):
    e = dict(os.environ, PYTHONPATH=arm, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_THREADS=str(thr), **env)
    try: p = subprocess.run([sys.executable, "-B", __file__, "--one", name], env=e, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired: return ["timeout", None], ""
    r = [l[3:] for l in p.stdout.splitlines() if l.startswith("@@")]
    pc = [l for l in (p.stdout + p.stderr).splitlines() if l.startswith("PRUNECHK fail")]
    return (json.loads(r[0]) if r else ["crash", None]), len(pc)


def main():
    arm, ver, outf = sys.argv[1:4]; thr = [int(t) for t in sys.argv[4:]] or [1]
    sh = [int(t) for t in os.environ.get("SHARD", "0/1").split("/")]; done = set(); FL = open(os.environ["FLAGS"]).read().split() if "FLAGS" in os.environ else None
    with open(outf, "w") as o:
        for name, z, fl in cases():
            if name in done: continue
            done.add(name); fl = FL or fl
            if len(done) % sh[1] != sh[0]: continue
            sets = [()] + ([(f,) for f in fl] if ver == "tip" else [tuple("ENOMOTO_T_" + f for f in R039)] + [("ENOMOTO_T_" + f,) for f in R039])
            for t in thr:
                for st in sets:
                    r, _ = run(arm, name, t, {f: "0" for f in st})
                    ok = r[0].endswith("optimal") and abs(r[1] - z) <= 2e-6 * max(1, abs(z))
                    rec = {"name": name, "z": z, "t": t, "off": st if len(st) < 3 else ["ALL"], "r": r, "ok": ok}
                    if not ok:
                        g, k = run(arm, name, t, {**{f: "0" for f in st}, "ENOMOTO_MIP_PRUNECHK": "1", "ENOMOTO_MIP_DEBUG_PRUNECHK": "1"})
                        rec["g"] = g; rec["fails"] = k; rec["gok"] = g[0].endswith("optimal") and abs(g[1] - z) <= 2e-6 * max(1, abs(z))
                    o.write(json.dumps(rec) + "\n"); o.flush()


if sys.argv[1] == "--one": solve(sys.argv[2])
else: main()
