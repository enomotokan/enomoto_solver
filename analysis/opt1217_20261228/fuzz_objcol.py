"""目的の列が暗黙の整数・一般整数の小さい問題 (makespan の形・重みつきの割り当て・一般整数の費用) を HiGHS と比べる。
python3 fuzz_objcol.py <始めの種> <数> <スレッド数>。3 つの札 (ROOT_OBJCOL・CUTINC_BOX・CUTINF_INC) は環境変数で渡す。食い違いと、札が働いた数を出す"""
import os, random, re, sys, tempfile
os.environ["ENOMOTO_MIP_LOG"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../scripts"))
import highspy  # noqa: E402
import run_miplib_benchmark as rb  # noqa: E402
from pathlib import Path  # noqa: E402
from enomoto_solver import benchmark_highs as bh  # noqa: E402
s0, N, T = map(int, sys.argv[1:4]); bad = 0; hit = [0, 0, 0]; opt = 0


def make(s):
    r = random.Random(s); kind = s % 4; m = r.randint(3, 7); n = r.randint(8, 26); rows = []; cost = {}; ints = []; bnd = {}
    x = lambda i, j: f"x{i}_{j}"
    ints += [x(i, j) for i in range(m) for j in range(n)]
    for v in ints: bnd[v] = (0, 1)
    for j in range(n): rows.append(({x(i, j): 1 for i in range(m)}, "=", 1))
    w = [[r.choice([1, 2, 3, 4, 6, 8]) if kind != 3 else r.randint(5, 30) for _ in range(n)] for _ in range(m)]
    if kind in (0, 3):  # 最大の負荷を小さく (T は連続、kind 3 は 2 本の T)
        for k in range(1 + (kind == 3)):
            t = f"T{k}"; cost[t] = 1 + k; bnd[t] = (0, 999)
            for i in range(k, m, 1 + (kind == 3)): rows.append(({**{x(i, j): w[i][j] for j in range(n)}, t: -1}, "<", 0))
    elif kind == 1:  # 最小の負荷を大きく
        cost["T"] = -1; bnd["T"] = (0, 999)
        for i in range(m): rows.append(({**{x(i, j): w[i][j] for j in range(n)}, "T": -1}, ">", 0))
    else:  # 一般整数の箱の数
        for i in range(m):
            y = f"y{i}"; ints.append(y); bnd[y] = (0, 9); cost[y] = r.randint(1, 5)
            rows.append(({**{x(i, j): w[i][j] for j in range(n)}, y: -r.randint(5, 11)}, "<", 0))
    for _ in range(r.randint(0, 5)):
        q = r.sample(range(m * n), 4); rows.append(({x(k // n, k % n): 1 for k in q}, "<", r.randint(1, 2)))
    return rows, cost, ints, bnd


def lp(rows, cost, ints, bnd, f):
    e = lambda d: " ".join(f"{c:+g} {v}" for v, c in d.items())
    f.write("Minimize\n obj: " + e(cost) + "\nSubject To\n")
    for k, (d, o, b) in enumerate(rows): f.write(f" c{k}: {e(d)} {dict(zip('<>=', ('<=', '>=', '=')))[o]} {b}\n")
    f.write("Bounds\n" + "".join(f" {l} <= {v} <= {u}\n" for v, (l, u) in bnd.items()) + "General\n " + " ".join(ints) + "\nEnd\n")


for s in range(s0, s0 + N):
    d = tempfile.mkdtemp(); f = d + "/p.lp"; lp(*make(s), open(f, "w"))
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("mip_rel_gap", 0.0); h.setOptionValue("time_limit", 20.0)
    h.readModel(f); h.writeModel(d + "/p.mps"); h.run(); st = h.modelStatusToString(h.getModelStatus()); z = h.getInfo().objective_function_value
    if st not in ("Optimal", "Infeasible"): continue
    sys.stderr.flush(); keep = os.dup(2); log = open(d + "/log", "w"); os.dup2(log.fileno(), 2)
    try: r = rb._read_our_model_compat(bh, Path(d + "/p.mps"))[0].solve(None, False, 20.0, None, None, T); q = (r["status"], r["objective"])
    finally: os.dup2(keep, 2); os.close(keep); log.close()
    L = open(d + "/log").read()
    for k, a in enumerate(("MIP: ROOT_OBJCOL: round", "CUTINF_INC: no solution")): hit[k] += a in L
    hit[2] += bool(re.search(r"incumbent inside the bounds \d+, outside [1-9]", L))
    if st == "Optimal" and q[0] == "optimal": opt += 1
    if (st == "Infeasible") != (q[0] == "infeasible") and q[0] != "time_limit" or st == "Optimal" and q[0] == "optimal" and abs(q[1] - z) > 1e-6 * max(1, abs(z)): bad += 1; print("BAD", s, st, z, q, flush=True)
print(f"種 {s0}〜 {N} 問 {T}T: 最適 {opt} 食い違い {bad}、締めた {hit[0]}・根の証明 {hit[1]}・外の暫定解を切るカット {hit[2]}")
