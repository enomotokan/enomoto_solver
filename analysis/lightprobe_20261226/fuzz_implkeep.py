"""試作 ENOMOTO_MIP_IMPLKEEP の fuzz: 0-1 列が一般整数・連続列の境界を決める小さな問題 (段取り・平行列・等式つき) を HiGHS と突き合わせる。
python3 fuzz_implkeep.py 作業木 件数 種の初め スレッド"""
import os, random, re, subprocess, sys, tempfile, json
from concurrent.futures import ThreadPoolExecutor
import highspy
WT, N, S0, TH = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]; ARMS = ["", "k", "p", "kp"]; T = tempfile.mkdtemp(dir=os.environ.get("FZTMP"))
def make(s):
    r = random.Random(s); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 1e-9); nb, ng = r.randint(4, 14), r.randint(3, 10); inf = highspy.kHighsInf; I = highspy.HighsVarType.kInteger
    for _ in range(nb): h.addVar(0, 1)
    for _ in range(ng): h.addVar(r.choice([0, 0, -3]), r.randint(3, 20))
    for j in range(nb + ng): h.changeColCost(j, r.choice([0, r.randint(-9, 9), r.randint(1, 20)]))
    for j in range(nb + ng):
        if j < nb or r.random() < .7: h.changeColIntegrality(j, I)
    G = lambda: nb + r.randrange(ng)
    for _ in range(r.randint(4, 14)):  # x_j = v のときだけ y が動ける
        j, k, u = r.randrange(nb), G(), r.randint(1, 12); s1 = r.choice([1, 1, -1]); h.addRow(-inf, u if s1 > 0 else r.randint(0, 5) , 2, [j, k], [-u * s1 if s1 < 0 else float(r.randint(-u, u)) or 1.0, 1.0])
    for _ in range(r.randint(1, 5)):
        k = r.randint(2, min(6, nb)); q = r.sample(range(nb), k); a = 1 if r.random() < .4 else -inf; h.addRow(a, 1, k, q, [1.0] * k)
    for _ in range(r.randint(2, 7)):
        k = r.randint(2, min(7, nb + ng)); q = r.sample(range(nb + ng), k); v = [float(r.choice([-5, -3, -2, -1, 1, 2, 3, 5, 7])) for _ in q]; b = r.randint(0, 15); m = r.random(); h.addRow(b if m < .15 else -inf, b, k, q, v) if m < .6 else h.addRow(b * .5, inf, k, q, v)
    if r.random() < .5:  # 平行列: ある一般整数列の写しを足す
        j = G(); st = h.getLp().a_matrix_; x = h.getColEntries(j); lp = h.getLp(); h.addCol(lp.col_cost_[j], 0, r.randint(1, 5), len(x[1]), x[1], x[2]); h.changeColIntegrality(h.getNumCol() - 1, lp.integrality_[j])
    return h
def one(s):
    h = make(s); f = f"{T}/{s}.mps"; h.writeModel(f); h.run(); st = h.getModelStatus(); z = h.getInfo().objective_function_value if st == highspy.HighsModelStatus.kOptimal else None; R = []
    for a in ARMS:
        env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=WT + "/python", ENOMOTO_MIP_THREADS=TH, ENOMOTO_MIP_REL_GAP="1e-9", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_PREMARG="rdcvsp")
        if a: env["ENOMOTO_MIP_IMPLKEEP"] = a
        r = subprocess.run([sys.executable, WT + "/scripts/run_miplib_benchmark.py", "--worker-ours", f, "--time-limit", "60", "--threads", TH], env=env, capture_output=True, text=True, cwd=WT); q = next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")), {"status": "落ちた " + r.stderr[-200:]})
        used = [sum(int(x) for x in re.findall(p, r.stderr + r.stdout)) for p in (r"IMPLKEEP k: (\d+) of", r"IMPLKEEP p: (\d+) implied")]; o = q.get("objective"); ok = (z is None and o is None and "infeasible" in str(q["status"])) or (z is not None and q["status"] == "optimal" and abs(o - z) <= 1e-5 * max(1, abs(z))); R.append((a, ok, used, q["status"], o))
    os.remove(f); return s, str(st), z, R
bad = 0; use = {a: [0, 0] for a in ARMS}; opt = 0
with ThreadPoolExecutor(4 if TH == "1" else 1) as ex:
    for s, st, z, R in ex.map(one, range(S0, S0 + N)):
        opt += z is not None
        for a, ok, u, *w in R:
            use[a][0] += u[0] > 0; use[a][1] += u[1] > 0
            if not ok: bad += 1; print("食い違い", s, st, z, a, w, flush=True)
print(f"{N} 問 × {len(ARMS)} ({TH}T、種 {S0}〜): HiGHS で最適 {opt}、食い違い {bad}、含意が渡った問題の数 [k, p] {use}")
