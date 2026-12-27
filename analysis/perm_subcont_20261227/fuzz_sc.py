"""SUBCONT の続きが起きる形の fuzz: python3 fuzz_sc.py 問題数 [開始の種] [スレッド] [並列]
割り当て (Σ_k x_ik = 1) に、時間枠の容量と乱数の両立の行を足した小さな 0-1 問題 (10teams に似た、費用が粗く同点の多い形)。サブ MIP の上限を 1 ノードに下げ
(ENOMOTO_T_MIP_SUBMIP_NOSOL_CAP=1・NODES_MULT_ROOT=0.004)、root reduced cost と LP face が同じ問題のときに必ず続くようにし、HiGHS (mip_rel_gap=0) と状態・最適値を比べる。
同じ種を札 切・入 の両方で解く。続きの起きた回数はログの SUBCONT の行で数える。"""
import os, random, subprocess, sys, json
from concurrent.futures import ThreadPoolExecutor
def gen(seed):
    g = random.Random(seed); G = g.randint(8, 18); K = g.randint(6, 12); n = G * K
    z = g.uniform(0.45, 0.7); c = [0 if g.random() < z else g.choice([1, 1, 2, 3, 5]) for _ in range(n)]
    rows = [([(i * K + k, 1.0) for k in range(K)], 1.0, 1.0) for i in range(G)]
    t, wm = g.uniform(0.75, 1.15), g.choice([1, 3, 7])
    for _ in range(g.randint(G, 3 * G)):
        a = [(j, float(g.randint(1, wm))) for j in sorted(g.sample(range(n), g.randint(n // 6, n // 2)))]
        r = float(max(wm, round(sum(v for _, v in a) / K * t * g.uniform(0.9, 1.2))))
        rows.append((a, r, r) if wm == 1 and g.random() < 0.15 else (a, -float("inf"), r) if g.random() < 0.8 else (a, max(1.0, r - wm), float("inf")))
    return n, c, rows
def one(seed, th):
    n, c, rows = gen(seed)
    import highspy
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", 20.0)
    for j in range(n): h.addVar(0.0, 1.0); h.changeColCost(j, float(c[j])); h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for a, l, u in rows: h.addRow(max(l, -1e30), min(u, 1e30), len(a), [j for j, _ in a], [v for _, v in a])
    h.run(); out = [h.modelStatusToString(h.getModelStatus()).lower(), h.getInfo().objective_function_value]
    from enomoto_solver import Model
    M = Model(); x = [M.add_variable(int, 0, 1) for _ in range(n)]; M.set_objective(sum(cc * v for cc, v in zip(c, x)))
    for a, l, u in rows:
        e = sum(v * x[j] for j, v in a)
        if l == u: M.add_constraint(e == l)
        elif l > -1e30: M.add_constraint(e >= l)
        else: M.add_constraint(e <= u)
    s = M.solve(threads=th, time_limit=20)
    bad = 0
    if s.status == "optimal":
        X = [v.value for v in x]
        bad = max([0] + [max(l - y, y - u) for a, l, u in rows for y in [sum(v * X[j] for j, v in a)]])
    print(json.dumps([out, [s.status, s.objective, bad]]))
if __name__ == "__main__":
    if sys.argv[1] == "one": one(int(sys.argv[2]), int(sys.argv[3])); sys.exit()
    N, S, T, P = int(sys.argv[1]), *[int(v) for v in (sys.argv[2:] + ["0", "1", "4"][len(sys.argv) - 2:])]
    def run(a):
        s, on = a
        e = dict({k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}, OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_T_MIP_SUBMIP_NOSOL_CAP="1", ENOMOTO_T_MIP_SUBMIP_NODES_MULT_ROOT="0.004", ENOMOTO_MIP_SUBCONT=on, PYTHONPATH=os.path.dirname(os.path.abspath(__file__)) + "/../../python")
        r = subprocess.run([sys.executable, __file__, "one", str(s), str(T)], env=e, capture_output=True, text=True, timeout=120)
        return s, on, (json.loads(r.stdout.splitlines()[-1]) if r.returncode == 0 else ["落ちた", r.stderr[-300:]]), r.stderr.count("SUBCONT: the root"), r.stderr.count("root reduced cost: ")
    bad = went = rrc = tl = 0; st = {}
    with ThreadPoolExecutor(P) as ex:
        for s, on, r, c, q in ex.map(run, [(s, o) for s in range(S, S + N) for o in ("0", "1")]):
            went += c > 0; rrc += q > 0
            if r[0] == "落ちた": bad += 1; print("落ちた", s, on, r[1]); continue
            (hs, ho), (os_, oo, v) = r; st[os_] = st.get(os_, 0) + 1
            if "time" in hs or "time" in os_: tl += 1; continue
            if hs != os_ or os_ == "optimal" and (abs(ho - oo) > 1e-6 * (1 + abs(ho)) or v > 1e-6): bad += 1; print("食い違い", s, on, r)
    print("誤り", bad, "/", 2 * N, "続きが起きた", went, "root reduced cost が動いた", rrc, "時間切れ", tl, st)
