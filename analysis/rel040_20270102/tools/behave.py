"""境目の入力での返り値・例外・属性の型を 1 行ずつ出す (版どうしを diff する): behave.py 版の置き場 (site なら入っている wheel)"""
import io, math, os, sys, tempfile, warnings, contextlib
if sys.argv[1] != "site": sys.path.insert(0, sys.argv[1] + "/python")
import enomoto_solver as e
from enomoto_solver import Model, Function, quicksum
inf = math.inf; warnings.simplefilter("always")
def show(n, f):
    b = io.StringIO()
    with warnings.catch_warnings(record=True) as w, contextlib.redirect_stdout(b):
        warnings.simplefilter("always")
        try: r = repr(f())
        except BaseException as x: r = f"{type(x).__name__}: {x}"
    print(n, "|", r, "|", [f"{x.category.__name__}: {x.message}".replace(tempfile.gettempdir(), "") for x in w])
def V(t, l, u, **k): M = Model(); v = M.add_variable(t, l, u, **k); return v.lb, v.ub, type(v.lb).__name__, type(v.ub).__name__, v.vtype, v.name, repr(v), repr(M)
for t in (float, int, "integer", "continuous", "bool", bool):
    for l, u in ((0, 10), (0.5, 2.5), (-inf, inf), (-1e20, 1e20), (-1e19, 1e25), (inf, inf), (-inf, -inf), (1e20, 1e21), (math.nan, 1), (3, 2), ("0", 1), (None, 1)): show(f"var {t} {l} {u}", lambda: V(t, l, u))
show("name", lambda: V(float, 0, 1, name="a b")); show("name int", lambda: V(float, 0, 1, name=3))
def lp(c, sense="minimize", t=float, **k):
    M = Model(); x = M.add_variable(t, 0, 10, name="x"); y = M.add_variable(t, 0, 10, name="y"); M.set_objective(3 * x + 2 * y + 1, sense=sense)
    for g in c(x, y): M.add_constraint(g)
    s = M.solve(log=False, **k); val = (x.value, y.value) if s.objective is not None else None; return repr(s), s.status, s.objective, val, s.best_bound, s.mip_gap, s.nodes, s.node_limit_hit, type(s.objective).__name__, sorted(vars(s)) if hasattr(s, "__dict__") else None
for t in (float, int):
    show(f"ge {t}", lambda: lp(lambda x, y: [x + y >= 3.5], t=t)); show(f"max {t}", lambda: lp(lambda x, y: [x + 2 * y <= 7.5], "maximize", t=t)); show(f"inf {t}", lambda: lp(lambda x, y: [x + y >= 35], t=t)); show(f"eq {t}", lambda: lp(lambda x, y: [x + y == 3], t=t))
    show(f"dist {t}", lambda: lp(lambda x, y: [x + y >= 35], t=t, distinguish_infeasible_unbounded=True)); show(f"none {t}", lambda: lp(lambda x, y: [], t=t)); show(f"tl0 {t}", lambda: lp(lambda x, y: [x + y >= 3.5], t=t, time_limit=0.0)); show(f"nl0 {t}", lambda: lp(lambda x, y: [x + y >= 3.5], t=t, node_limit=0))
    for r in (1e19, 1e20, 1e30, inf, -1e20, -inf, math.nan): show(f"rhs<= {r} {t}", lambda: lp(lambda x, y: [x + y <= r], t=t)); show(f"rhs>= {r} {t}", lambda: lp(lambda x, y: [x + y >= r], t=t)); show(f"rhs== {r} {t}", lambda: lp(lambda x, y: [x + y == r], t=t))
    for s in ("auto", "simplex", "ipm_crossover", "interior", None, "bad"): show(f"solver {s} {t}", lambda: lp(lambda x, y: [x + y >= 3.5], t=t, lp_solver=s)); show(f"solver {s} 非有界 {t}", lambda: lp(lambda x, y: [x + y >= 35], t=t, lp_solver=s, distinguish_infeasible_unbounded=True))
for k in ({"threads": 0}, {"threads": -1}, {"threads": 100}, {"seed": 5}, {"seed": -1}, {"seed": True}, {"seed": 1.5}, {"time_limit": -1}, {"mip_rel_gap": -1}, {"root_solver": "simplex"}, {"nokey": 1}): show(f"引数 {k}", lambda: lp(lambda x, y: [x + y >= 3.5], t=int, **k))
def noobj(): M = Model(); x = M.add_variable(float, 0, 1); M.add_constraint(x >= .5); return M.solve(log=False), x.value, repr(M)
show("目的なし", noobj); show("空", lambda: Model().solve(log=False)); show("値なし", lambda: Model().add_variable(float, 0, 1).value)
def ub(): M = Model(); z = M.add_variable(float, -inf, inf); M.set_objective(z); M.add_constraint(z <= 5); return M.solve(log=False).status, M.solve(log=False, distinguish_infeasible_unbounded=True).status
show("非有界", ub)
MPS = "NAME T\nROWS\n N o\n L c1\n G c2\n E c3\nCOLUMNS\n    M1  'MARKER'  'INTORG'\n    a  o  1  c1  1\n    a  c2  1\n    M2  'MARKER'  'INTEND'\n    b  o  2  c1  1\n    b  c3  1  zz  1\n    a2  o  -1  c3  1\nRHS\n    R  c1  9.5  c2  1\n    R  c3  4  o  -7\nRANGES\n    R  c1  3\nBOUNDS\n UP B a 8\n UP B b 1e20\n LO B b -1e30\n UP B a2 3\nENDATA\n"
d = tempfile.mkdtemp(); P = os.path.join(d, "t.mps"); open(P, "w").write(MPS)
import gzip; gzip.open(P + ".gz", "wt").write(MPS)
def rd(p, mod=False):
    M = Model(); M.readModel(p); a = [(v.name, v.vtype, v.lb, v.ub, v is M.get_variable(v.name), v.index if hasattr(v, "index") else None) for v in M.variables]; r0 = repr(M)
    if mod: z = M.add_variable(int, 0, 5, name="a"); M.add_constraint(M.variables[1] + z <= 4); a.append((M.get_variable("a") is z, len(M.variables), M.variables[-1] is z))
    s = M.solve(log=False); return a, r0, repr(M), repr(s), [v.value for v in M.variables]
show("mps", lambda: rd(P)); show("mps.gz", lambda: rd(P + ".gz")); show("mps 足す", lambda: rd(P, True)); show("mps なし", lambda: rd("/nonexist/a.mps"))
def twice(): M = Model(); M.readModel(P); M.readModel(P)
show("2 度読み", twice); show("get なし", lambda: (lambda M: (M.readModel(P), M.get_variable("qq")))(Model())); show("read_model", lambda: (lambda M: (M.read_model(P), repr(M)))(Model()))
for n, s in {"二次": MPS.replace("ENDATA", "QUADOBJ\n a a 1\nENDATA"), "壊れた数": MPS.replace("9.5", "9.x"), "空": "", "終わりなし": MPS.replace("ENDATA\n", ""), "最大化": MPS.replace("ROWS", "OBJSENSE\n MAX\nROWS", 1), "CRLF": MPS.replace("\n", "\r\n"), "非有限": MPS.replace("9.5", "nan")}.items(): q = os.path.join(d, n + ".mps"); open(q, "w", newline="").write(s); show("mps " + n, lambda: rd(q))
def lits(): M = Model(); a, b, c = (M.add_variable(int, 0, 1) for _ in range(3)); M.add_or(a, b, c); M.add_implies(a, ~b); M.add_at_most_one(a, c); M.add_xor(a, b); M.add_equiv(b, c); M.set_objective(3 * a + 2 * b + 4 * c); s = M.solve(log=False); return repr(s), a.value, b.value, c.value
show("論理", lits); show("__version__", lambda: getattr(e, "__version__", None) is not None); show("積", lambda: (lambda M: M.add_variable(float, 0, 1) * M.add_variable(float, 0, 1))(Model())); show("quicksum", lambda: quicksum([1, 2]))
def logt(): M = Model(); x = M.add_variable(int, 0, 9); M.set_objective(-x); M.add_constraint(2 * x <= 11); return M.solve()
b = io.StringIO()
