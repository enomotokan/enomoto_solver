"""下界の確かめ: 時間・ノードの上限をわざと短くして、途中で止めた解でも best_bound <= 最適値 <= 目的値 か、実行不能を言い張らないかを見る。
最適値は HiGHS (上限なし)。python fuzz_bound.py 問題数 [開始seed]。環境変数の ENOMOTO_* はそのまま渡す"""
import os, sys, random, importlib, math
R = os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")); N = int(sys.argv[1]); st = int(sys.argv[2]) if len(sys.argv) > 2 else 0
for d in ("scripts", "analysis/objint_20261112", "analysis/wrongans_20261112/seed14"): sys.path.insert(0, os.path.join(R, d))
sys.argv = ["x", "0"]
import enomoto_solver as E
mods = [importlib.import_module(m) for m in ("mip_fuzz_binpack", "mip_fuzz_sym_infeas", "mip_fuzz_symmetric", "fuzz_slack", "fuzz_objint")]
LIM, LAST = {}, {}
orig = E.Model.solve
def solve(self, *a, **k):
    k.update(LIM); s = orig(self, *a, **k); LAST["s"] = s; return s
E.Model.solve = solve
bad = stopped = opt = infe = err = 0
for seed in range(st, st + N):
    for m in mods:
        g = random.Random(seed * 7 + 1); LIM.clear()
        LIM.update({"node_limit": g.choice([0, 1, 3, 10])} if g.random() < 0.4 else {"time_limit": g.choice([0.01, 0.03, 0.1, 0.3])})
        lp = m.gen(seed); h = m.highs(lp); LAST.clear()
        try: m.ours(lp)
        except Exception as e:
            if "s" not in LAST: err += 1; print("err", m.__name__, seed, repr(e)[:100]); continue
        s = LAST["s"]; hs, ho = h[0], h[1]; fin = str(s.status)
        if hs == "Optimal":
            t = 1e-6 * (1 + abs(ho)); b, o = s.best_bound, s.objective
            wrong = fin.endswith("infeasible") or (b is not None and not math.isnan(b) and b > ho + t) or (o is not None and not math.isnan(o) and o < ho - t) or (fin.endswith("optimal") and abs(o - ho) > t)
        elif "nfeasible" in hs: wrong = fin.endswith("optimal"); infe += 1
        else: continue
        if fin.endswith("optimal"): opt += 1
        elif not fin.endswith("infeasible"): stopped += 1
        if wrong: bad += 1; print("BAD", m.__name__, seed, LIM, h[:2], fin, s.objective, s.best_bound, flush=True)
print("bad", bad, "optimal", opt, "stopped", stopped, "infeasible", infe, "err", err)
