"""同じ列の 1 列だけの行の食い違いを LP の入口・MIP の入口で確かめる。使い方: python3 lp_two_singletons.py 作業木 [threads]
p・q は 2 パスの伝播の最後に初めて 0 に決まり (行の並び順による)、y の行 2 本はその後の畳み込みで同時に 1 列になる。
値の差 d を変え、y + p = 1 と、y + q {=, >=, <=} 1 ± d の組。正解は、向きが食い違い d が許容 (1e-6 とした) を越えれば実行不能。"""
import os, re, sys, json; wt = sys.argv[1]; th = int(sys.argv[2]) if len(sys.argv) > 2 else 1
sys.path.insert(0, wt + "/python")
from enomoto_solver import Model
def run(kind, sense, d, cost, neg, env, lp):
    rd, wr = os.pipe(); pid = os.fork()
    if pid == 0:
        try:
            n = os.open("/dev/null", os.O_WRONLY); os.dup2(n, 1); os.dup2(n, 2); os.environ.update(env)
            M = Model(); F = lambda u=10: M.add_variable(float, 0, u)
            y, p, q, r, s, t, u = [F() for _ in range(7)]; z = M.add_variable(int if kind == "mip" else float, 0, 5); w = F()
            M.set_objective(cost * y + p + 2 * q + 3 * z + 2 * w)
            k = -1 if neg else 1; b = 1 + d if sense != "<=" else 1 - d
            M.add_constraint(k * y + k * p == k)
            e = y + q; M.add_constraint(e == b if sense == "=" else (e >= b if sense == ">=" else e <= b))
            M.add_constraint(p - r == 0); M.add_constraint(q - s == 0)          # r・s が決まってから p・q が 0 に決まる
            M.add_constraint(r + t == 2); M.add_constraint(s + u == 2)
            M.add_constraint(t == 2 + 0 * z); M.add_constraint(u == 2 + 0 * z); M.add_constraint(2 * z + 3 * w >= 4)
            a = M.solve(log=False, threads=th, **({"lp_solver": lp} if lp else {}))
            os.write(wr, json.dumps([a.status, a.objective, y.value if a.status == "optimal" else None]).encode())
        finally: os._exit(0)
    os.close(wr); b = os.read(rd, 9999); os.close(rd); os.waitpid(pid, 0)
    return json.loads(b) if b else ["crash", None, None]
bad = n = 0; ENV = [{}, {"ENOMOTO_T_EQPROP_ROUNDS": "0"}, {"ENOMOTO_T_PRESOLVE_FIXPOINT": "0"}]
for kind in ("lp", "mip"):
    for lp in ((None, "simplex", "ipm_crossover", "interior") if kind == "lp" else (None,)):
        for env in ENV:
            for sense in ("=", ">=", "<="):
                for d in (1.0, 1e-3, 1e-5, 3e-6, 3e-7, 1e-7, 1e-8, 1e-9, 1e-10, 0.0):
                    for cost in (1, -1):
                        for neg in (0, 1):
                            a = run(kind, sense, d, cost, neg, env, lp); n += 1
                            ok = a[0].startswith("infeasible") if d > 1e-6 else (a[0] == "optimal" or (d > 0 and a[0].startswith("infeasible")))
                            if not ok: bad += 1; print("BAD", kind, lp, env, "y+q", sense, d, "cost", cost, "neg", neg, a, flush=True)
print(f"誤り {bad} / {n}")
