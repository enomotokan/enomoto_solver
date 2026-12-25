"""試作 ENOMOTO_MIP_SUMSIDE の下界が最適値を越えないこと・答えが変わらないことを、対称な乱数の小さな MIP で確かめる。

ENOMOTO_MIP_SUMSIDE=x [ENOMOTO_MIP_FOLD=0] ENOMOTO_MIP_THREADS=1|4 python fuzz_sumside.py 子が動いた問題の数 [開始の種]
作り方: fuzz_fold.py の写し・輸送のほかに、箱詰め (同じ箱・同じ大きさの荷物、容量をきつくして実行不能も多い)、彩色 (同じ色)、
箱の費用つき (費用に連続列)。答えは HiGHS と、子の下界はログの SUMSIDE の行の値を最適値と比べる。
"""
import os, random, re, sys, tempfile
N = int(sys.argv[1]); seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
os.environ['ENOMOTO_MIP_LOG'] = '1'
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../drcr_20261110/fuzz_fold.py')).read().split('\nN = int(sys.argv[1])')[0]
sys.argv = ['fuzz_fold.py', '0', '0', 'mip']
exec(src)


def binpack(g):
    b = g.randint(2, 5); sizes = [g.randint(2, 9) for _ in range(g.randint(1, 3))]
    items = [s for s in sizes for _ in range(g.randint(1, 5))]
    cap = max(max(items), int(sum(items) / b * g.uniform(0.9, 1.3))); used = g.random() < 0.6; cont = g.random() < 0.3
    lo, up, c, it, rows, rlo, rup = [], [], [], [], [], [], []
    def var(l, u, k, i): lo.append(l); up.append(u); c.append(float(k)); it.append(i); return len(lo) - 1
    pc = {s: g.randint(0, 3) for s in sizes}
    x = [[var(0.0, 1.0, pc[s], True) for _ in range(b)] for s in items]
    y = [var(0.0, 1.0, g.choice([5, 5, 5]), True) for _ in range(b)] if used else None
    z = [var(0.0, 4.0, 2, False) for _ in range(b)] if cont else None
    for r in x: rows.append([(j, 1.0) for j in r]); rlo.append(1.0); rup.append(1.0)
    for k in range(b):
        r = [(x[i][k], float(items[i])) for i in range(len(items))] + ([(z[k], -1.0)] if cont else [])
        if used: r.append((y[k], -float(cap))); rlo.append(-inf); rup.append(0.0)
        else: rlo.append(-inf); rup.append(float(cap))
        rows.append(r)
    return lo, up, c, it, rows, rlo, rup


def color(g):
    n = g.randint(4, 8); k = g.randint(2, 4); n2 = n if g.random() < 0.5 else n | 1
    E = [(i, (i + d) % n2) for d in g.sample(range(1, n2 // 2 + 1), g.randint(1, min(2, n2 // 2))) for i in range(n2)]
    lo = [0.0] * (n2 * k + k); up = [1.0] * len(lo); c = [0.0] * (n2 * k) + [1.0] * k; it = [True] * len(lo)
    rows = [[(i * k + q, 1.0) for q in range(k)] for i in range(n2)]; rlo = [1.0] * n2; rup = [1.0] * n2
    for i, j in E:
        for q in range(k): rows.append([(i * k + q, 1.0), (j * k + q, 1.0), (n2 * k + q, -1.0)]); rlo.append(-inf); rup.append(0.0)
    return lo, up, c, it, rows, rlo, rup


tmp = tempfile.TemporaryFile('w+', errors='replace'); keep = os.dup(2)
ran = bad = tried = raised = ninf = childinf = 0
while ran < N:
    g = random.Random(seed * 7919 + 13); t = g.random(); tried += 1
    lp = binpack(g) if t < 0.45 else color(g) if t < 0.65 else gen(seed); seed += 1
    tmp.seek(0); tmp.truncate(); sys.stderr.flush(); os.dup2(tmp.fileno(), 2)
    try: st, z, x = ours(lp)
    finally: os.dup2(keep, 2)
    tmp.seek(0); log = tmp.read()
    if 'SUMSIDE: n ' not in log: continue
    ran += 1; hs, ho = highs(lp); ninf += hs == 'Infeasible'
    hm = {'Optimal': 'optimal', 'Infeasible': 'infeasible', 'Unbounded': 'unbounded'}.get(hs, hs)
    ok = hm in ('infeasible', 'unbounded') and st in ('infeasible', 'unbounded', 'infeasible_or_unbounded') or hm == st and (hm != 'optimal' or abs(ho - z) <= 1e-6 * (1 + abs(ho)) and feasible(lp, x))
    v = [float(a) for a in re.findall(r'SUMSIDE: .*?bound ([-+0-9.einf]+)', log)]
    raised += any('above the main' in l for l in log.splitlines())
    childinf += any(a == inf for a in v)
    over = hs == 'Optimal' and any(a > ho + 1e-6 * (1 + abs(ho)) for a in v)
    if not ok or over: bad += 1; print('BAD 種', seed - 1, hs, ho, st, z, v, flush=True)
print(f'子が動いた問題 {ran} (試し {tried}、種の終わり {seed})、食い違い {bad}、本体の下界を上げた {raised}、実行不能の問題 {ninf}、子が実行不能を示した {childinf}')
