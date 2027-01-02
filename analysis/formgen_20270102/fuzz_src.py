"""src の試作の照合: 乱数の小問題を 切・入 で解き、HiGHS の最適値と比べる: python3.13 fuzz_src.py 件数 開始種 形(c|k|g) 環境=値 [環境=値...]
形: c・k = ../formsrc_20270102/fuzz.py の網の設計・隠れたナップサック、g = tools/fuzz2.py と同じ型 (下限のある流れ・一般の整数・不足と余りの列を混ぜる)。
前処理と根の前の LCG を切って根まで届かせる。PYTHONPATH で版を選ぶ。入の側のログの `CAPAGG` の行でカットの本数を数える。"""
import importlib.util, json, os, random, subprocess, sys, collections
from pathlib import Path
import numpy as np
D = Path(__file__).resolve().parent; INF = float("inf"); sp_ = importlib.util.spec_from_file_location("fz", D.parent / "formsrc_20270102/fuzz.py"); fz = importlib.util.module_from_spec(sp_); sp_.loader.exec_module(fz)
def gen_g(seed):
    r = random.Random(seed); V = r.randint(2, 5); C = r.randint(1, 2); lb = []; ub = []; I = []; R = []; c = []
    def col(l, u, i, k): lb.append(float(l)); ub.append(float(u)); I.append(bool(i)); c.append(float(k)); return len(c) - 1
    bal = collections.defaultdict(dict); E = [(a, b) for a in range(V) for b in range(a + 1, V) if r.random() < .8] or [(0, 1)]; joint = []
    for a, b in E:
        F = {}
        for k in range(C):
            f = col(0. if r.random() < .9 else 1., INF if r.random() < .6 else r.randint(4, 12), False, r.randint(0, 3)); g = col(0., INF, False, r.randint(0, 3)) if r.random() < .6 else None; F[f] = 1.
            bal[a, k][f] = -1.; bal[b, k][f] = 1.
            if g is not None: F[g] = 1.; bal[a, k][g] = 1.; bal[b, k][g] = -1.
        u = sorted(r.sample([1, 2, 3, 4, 5, 7, 11, 20], r.randint(1, 3))); z = [col(0, 1 if r.random() < .8 else r.randint(2, 3), True, r.randint(2, 20)) for _ in u]; s = r.choice([1., 1., -1., 2.])
        row = {**{f: s * a for f, a in F.items()}, **{j: -s * q for j, q in zip(z, u)}}; d = s * r.choice([0, 0, 0, 1]); R.append((row, -INF, d) if s > 0 else (row, d, INF))
        if len(z) > 1 and r.random() < .6: R.append(({j: 1. for j in z}, -INF, 1.))
        if r.random() < .3: R.append(({z[0]: -2., next(iter(F)): 1.}, -INF, r.choice([0., 3.])))          # 同じ流れを押さえる 2 本目の行
    for (a, k), d in bal.items():
        d = dict(d); q = float(r.randint(-5, 9)) if r.random() < .8 else 0.
        if r.random() < .6: d[col(0, INF, False, r.randint(20, 60))] = 1.
        if r.random() < .5: d[col(0, INF, False, 0)] = -1.
        R.append((d, q, q if r.random() < .6 else INF))
    return lb, ub, c, I, [sorted(d.items()) for d, _, _ in R], [a for _, a, _ in R], [b for _, _, b in R]
GEN = dict(c=fz.gen_c, k=fz.gen_k, g=gen_g)
if sys.argv[1] == "child":
    sys.path.insert(0, str(D.parents[1] / "scripts")); from mip_fuzz_bigm import ours, viol
    for s in range(int(sys.argv[3]), int(sys.argv[3]) + int(sys.argv[2])):
        p = GEN[sys.argv[4]](s); print("SEED", s, file=sys.stderr, flush=True)
        if not p[4]: continue                                                   # 行のない問題は対象外
        st, z, x = ours(p); w = viol(p, x) if x else None; print("R " + json.dumps([s, st, z, w[0] if w else None]), flush=True)
    sys.exit()
N, S0, a = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]; on = dict(t.split("=", 1) for t in sys.argv[4:])
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(ENOMOTO_MIP_THREADS=os.environ.get("T", "1"), OPENBLAS_NUM_THREADS="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_PRELCG="0", ENOMOTO_MIP_ROOTLCG="0")
R = {}; W = {}
for o in (0, 1):
    q = subprocess.run([sys.executable, __file__, "child", str(N), str(S0), a], env=base | (on if o else {}), capture_output=True, text=True); R[o] = {r[0]: r[1:] for r in (json.loads(l[2:]) for l in q.stdout.splitlines() if l.startswith("R "))}; W[o] = q.stderr
hit = set(); cuts = 0; cur = None
for l in W[1].splitlines():
    if l.startswith("SEED"): cur = int(l.split()[1])
    if l.startswith("CAPAGG:"):
        k = int(l.split(" cuts ")[1].split()[0]); cuts += k
        if k: hit.add(cur)
bad = [0, 0]; inf = 0
for s in range(S0, S0 + N):
    if not GEN[a](s)[4]: N -= 1; continue
    t, z = fz.highs(GEN[a](s)); inf += t != "optimal"
    for o in (0, 1):
        r = R[o].get(s); ok = r is not None and (r[0] == "infeasible" if t == "infeasible" else r[0] == "optimal" and abs(r[1] - z) <= 1e-5 * (1 + abs(z)) and (r[2] or 0) <= 2e-6)
        if not ok:
            bad[o] += 1
            if bad[o] <= 5: print("食い違い", a, "入" if o else "切", s, r, "HiGHS", t, z)
print(f"{a}: {N} 件 (解なし {inf})、行が出た問題 {len(hit)} (行 {cuts})、食い違い 切 {bad[0]} 入 {bad[1]}、暫定解を切る警告 切 {W[0].count('cuts off the incumbent')} 入 {W[1].count('cuts off the incumbent')} panic {W[1].count('panicked')}", flush=True)
