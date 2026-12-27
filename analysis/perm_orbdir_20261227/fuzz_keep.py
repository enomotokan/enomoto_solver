"""彩色の形の乱数問題 (静的な packing のオービトープが出る) で、ORBDIR の固定が最適解を残すかを確かめる。
python3 fuzz_keep.py <作業木> <問題数> <開始の種> <並列数> [ORBDIR の値 (既定 ga)]
解の突き合わせだけでは、最適解を先に見つけていると誤った固定を見落とす。そこで前処理の後の境界 (ENOMOTO_MIP_DIAG_PREDUMP) を元の問題に入れて
HiGHS で解き、最適値が元と同じかを見る (固定の確かめ)。別に、求解の答えも HiGHS と比べる (答えの確かめ)。"""
import json, os, random, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
import highspy
WT, N, S0, NP = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]); OD = sys.argv[5] if len(sys.argv) > 5 else "ga"
TMP = tempfile.mkdtemp(prefix="orbdir_")
def gen(seed, f):
    g = random.Random(seed); s = g.randint(3, 6); r = g.randint(s, 13); dens = g.choice([0.25, 0.4, 0.55]); same = g.random() < 0.4
    eq = [g.random() < g.choice([0, 0.3, 1]) for _ in range(r)]; w = [1 if same else g.randint(1, 9) for _ in range(r)]; E = [(a, b) for a in range(r) for b in range(a) if g.random() < dens]
    use = g.random() < 0.4; cap = g.randint(2, 5) if g.random() < 0.5 else 0; rows = []; ent = {}
    v = lambda i, c: f"x{i}_{c}"
    def row(ty, rhs, t): n = f"r{len(rows)}"; rows.append((ty, n, rhs)); [ent.setdefault(k, []).append((n, a)) for k, a in t]
    for i in range(r): row("E" if eq[i] else "L", 1, [(v(i, c), 1) for c in range(s)])
    for a, b in E:
        for c in range(s): row("L", 1, [(v(a, c), 1), (v(b, c), 1)])
    for c in range(s):
        if cap: row("L", cap, [(v(i, c), 1) for i in range(r)])
        if use: row("L", 0, [(v(i, c), 1) for i in range(r)] + [(f"y{c}", -r)])
    cols = [v(i, c) for i in range(r) for c in range(s)] + ([f"y{c}" for c in range(s)] if use else []); g.shuffle(cols); fee = g.randint(1, 9)
    with open(f, "w") as o:
        o.write("NAME F\nROWS\n N obj\n" + "".join(f" {t} {n}\n" for t, n, _ in rows) + "COLUMNS\n M 'MARKER' 'INTORG'\n")
        for k in cols:
            o.write(f" {k} obj {fee if k[0] == 'y' else -w[int(k[1:].split('_')[0])]}\n" + "".join(f" {k} {n} {a}\n" for n, a in ent.get(k, [])))
        o.write(" M 'MARKER' 'INTEND'\nRHS\n" + "".join(f" R {n} {b}\n" for _, n, b in rows if b) + "BOUNDS\n" + "".join(f" UP B {k} 1\n" for k in cols) + "ENDATA\n")
def hs(f, B=()):
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 0.0); h.readModel(f)
    for j, lo, up in B: h.changeColBounds(j, lo, up)
    h.run(); st = h.getModelStatus(); return "inf" if st == highspy.HighsModelStatus.kInfeasible else round(h.getInfo().objective_function_value, 6) if st == highspy.HighsModelStatus.kOptimal else "?"
def one(seed):
    f = f"{TMP}/{seed}.mps"; d = f"{TMP}/{seed}.pd"; gen(seed, f)
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SEED=str(seed % 5), ENOMOTO_MIP_ORBDIR=OD)
    cmd = [sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", "20", "--threads", "1"]
    a = subprocess.run(cmd, env=e, capture_output=True, text=True); subprocess.run(cmd, env=dict(e, ENOMOTO_MIP_DIAG_PREDUMP=d), capture_output=True)
    js = [l for l in a.stdout.splitlines() if l.startswith("{")]; j = json.loads(js[-1]) if js else {"status": "crash"}
    ans = "inf" if j["status"] == "infeasible" else round(j["objective"], 6) if j["status"] == "optimal" else j["status"]
    base = hs(f); kept = None
    if os.path.exists(d):
        L = open(d).read().split("\n"); B = [(int(t[1]), max(float(t[4]), 0), min(float(t[5]), 1)) for t in map(str.split, L) if t and t[0] == "C"]
        if B: kept = hs(f, B) if all(a <= b for _, a, b in B) else "inf"
        for x in (d,): os.unlink(x)
    if ans == base and kept in (None, base): os.unlink(f)
    return seed, base, ans, kept, "ORBDIR: REPROBE" in a.stderr and ": taken" in a.stderr, "-> static" in a.stderr
c = dict(問題=0, 採った=0, 固定を確かめた=0, 採って固定を確かめた=0, 実行不能=0, 答えの誤り=0, 固定の誤り=0)
with ThreadPoolExecutor(NP) as ex:
    for s, base, ans, kept, tk, _ in ex.map(one, range(S0, S0 + N)):
        c["問題"] += 1; c["採った"] += tk; c["固定を確かめた"] += kept is not None; c["採って固定を確かめた"] += tk and kept is not None; c["実行不能"] += base == "inf"
        if ans != base: c["答えの誤り"] += 1; print("答え", s, base, ans, flush=True)
        if kept not in (None, base): c["固定の誤り"] += 1; print("固定", s, base, kept, "採った" if tk else "", TMP, flush=True)
print(OD, c)
