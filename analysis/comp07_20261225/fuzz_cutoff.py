"""打ち切り値つきの再スタートの fuzz: 打ち切り値 (ENOMOTO_MIP_CUTOFF、「これ以上の解は要らない」) を最適値の下・ちょうど・少し上・大きく上に置き、
固定が 1 本でもあれば再スタートする形 (ENOMOTO_MIP_ROOTRESTART2=0・ENOMOTO_T_MIP_RESTART_FIRST_FAC=1e-6) で解く。環境変数は初回の読みが使い回されるので 1 回ごとに子プロセスで解く。
正しい答え: 打ち切り値 > 最適値なら最適値、打ち切り値 <= 最適値なら実行不能 (打ち切り値より良い解はない)。どの場合も最適値より悪い下界の誤り
(打ち切り値つきなので min(最適値, 打ち切り値) より大きい best_bound) も見る。
python fuzz_cutoff.py 問題数 [開始seed]。ほかの ENOMOTO_* はそのまま渡す"""
import os, sys, random, tempfile, json, re, math, importlib, collections, time
R = os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")); N = int(sys.argv[1]); st = int(sys.argv[2]) if len(sys.argv) > 2 else 0
sys.path.insert(0, os.path.join(R, "scripts")); sys.argv = ["x", "0"]
import mip_fuzz_sym_infeas as S, mip_fuzz_binpack as B
import enomoto_solver as E
inf = float("inf")


def cover(seed):
    """費用のばらつく被覆 (80 列)"""
    g = random.Random(seed); n, m = 80, 60; rows = [[(j, 1.0) for j in g.sample(range(n), 5)] for _ in range(m)]
    return [0.0] * n, [1.0] * n, [float(g.randint(20, 40)) for _ in range(n)], [True] * n, rows, [1.0] * m, [inf] * m


def mkp(seed):
    """2 本のナップサック (50 列、価値と重さに相関)"""
    g = random.Random(seed); n, m = 50, 2; A = [[g.randint(5, 60) for _ in range(n)] for _ in range(m)]
    c = [-float((A[0][j] + A[1][j]) // 2 + g.randint(0, 15)) for j in range(n)]
    return [0.0] * n, [1.0] * n, c, [True] * n, [[(j, float(a)) for j, a in enumerate(r)] for r in A], [-inf] * m, [float(sum(r) // 2) for r in A]


def ufl(seed):
    """容量つきの施設配置 (客は 1 つの施設へ。確率 1/4 で容量を減らして実行不能を混ぜる)"""
    g = random.Random(seed); nf, nc = g.randint(4, 6), g.randint(8, 12); n = nf + nf * nc; cap = float(int(5.5 * nc * (0.35 if g.random() < 0.75 else 1 / nf * 0.95)))
    c = [float(g.randint(40, 90)) for _ in range(nf)] + [float(g.randint(1, 40)) for _ in range(nf * nc)]; d = [g.randint(2, 9) for _ in range(nc)]
    rows = [[(nf + f * nc + k, 1.0) for f in range(nf)] for k in range(nc)] + [[(nf + f * nc + k, float(d[k])) for k in range(nc)] + [(f, -cap)] for f in range(nf)]
    return [0.0] * n, [1.0] * n, c, [True] * n, rows, [1.0] * nc + [-inf] * nf, [1.0] * nc + [0.0] * nf


def child(gen, seed, where):
    lp = gen(seed); h = S.highs(lp); ho = h[1]
    if h[0] != "Optimal":
        if "nfeasible" not in h[0]: return None
        cut = float(random.Random(seed).randint(-5, 200)); feas = False
    else:
        cut = {"below": ho - 1.0, "at": ho, "above": ho + 0.5, "far": ho + 5 + abs(ho)}[where]; feas = cut > ho + 1e-9
    os.environ["ENOMOTO_MIP_CUTOFF"] = repr(cut); os.environ["ENOMOTO_T_MIP_RESTART_FIRST_FAC"] = "1e-6"; os.environ["ENOMOTO_MIP_ROOTRESTART2"] = "0"; os.environ["ENOMOTO_MIP_LOG"] = "1"
    keep = {}; orig = E.Model.solve
    def solve(self, *a, **k): keep["s"] = orig(self, *a, **k); return keep["s"]
    E.Model.solve = solve
    try: S.ours(lp)
    except Exception:
        if "s" not in keep: raise
    s = keep["s"]; f = str(s.status); t = 1e-6 * (1 + abs(ho)) if h[0] == "Optimal" else 0
    if feas: bad = not f.endswith("optimal") or abs(s.objective - ho) > t or (s.best_bound is not None and s.best_bound > ho + t)
    else: bad = f.endswith("optimal")
    return {"bad": bool(bad), "h": h[0], "ho": ho, "cut": cut, "st": f, "obj": s.objective, "bb": s.best_bound}


tot = collections.Counter(); t0 = time.time()
for seed in range(st, st + N):
    for nm, gen in (("cover", cover), ("mkp", mkp), ("ufl", ufl), ("binpack", B.gen)):
        for where in ("below", "at", "above", "far"):
            fd, path = tempfile.mkstemp(); rfd, wfd = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.dup2(fd, 1); os.dup2(fd, 2); os.close(rfd)
                try: os.write(wfd, json.dumps(child(gen, seed, where)).encode())
                except BaseException as e: os.write(wfd, json.dumps({"err": repr(e)[:200]}).encode())
                os._exit(0)
            os.close(wfd); out = b""
            while True:
                b = os.read(rfd, 65536)
                if not b: break
                out += b
            os.close(rfd); _, rc = os.waitpid(pid, 0); log = open(path, errors="replace").read(); os.close(fd); os.unlink(path)
            r = json.loads(out) if out else {"err": f"rc {rc}"}
            if r is None: tot["skip"] += 1; continue
            tot["n"] += 1; tot["err"] += "err" in r; tot["bad"] += bool(r.get("bad"))
            tot["both"] += bool(re.search(r"end: restart [1-9]", log)) and any(int(x) > 0 for x in re.findall(r'"dropped": (\d+)', log))
            tot["restarted"] += bool(re.search(r"end: restart [1-9]", log))
            tot["work_cap>0"] += any(int(x) > 0 for x in re.findall(r'"work_cap": (\d+)', log)); tot["dropped>0"] += any(int(x) > 0 for x in re.findall(r'"dropped": (\d+)', log))
            tot[r.get("st", "err").split(".")[-1]] += 1
            if "err" in r or r["bad"]: print("BAD" if r.get("bad") else "ERR", nm, seed, where, r, flush=True)
print("結果", dict(tot), "time", round(time.time() - t0, 1))
