"""試作 ENOMOTO_MIP_OBJUB の fuzz: 目的が連続の列 1 本の小さな MIP (最小最大・最大最小) で、HiGHS と最適値・状態が同じかを確かめる。

python fuzz_objub.py 問題の数 [開始の種] [札の並び (カンマ区切り)] [スレッド数]     (PYTHONPATH は試す版の enomoto_solver)
(文字 `3` は kcno と組で使う。例: kcno3,kcno3+)
型: 割り当て (z >= 機械の負荷)、段取り (大 M)、1 台の順序づけ (大 M の前後)、waihi の形 (開けた箱だけ z が覆う)、乱数の行つき。
目的の向き・係数・定数、z の境界、平行な列・目的に効かない連続列をまぜ、ときどき実行不能にする。最適値がたくさんの解でちょうど同じに
なる (整数の係数) ので、「持っている解がちょうど最適」の場合が多く出る。札に `+` を付けると `c` の境目を 0 にして (解が良くなるたびに
再スタート)、`~` を付けると見つけ手を切る。`!` を付けると ENOMOTO_MIP_IMPLBTOL=1 (`0!` は OBJUB なし)。`^` は ENOMOTO_MIP_TICKPAR=abc。`%` は ENOMOTO_MIP_STARTMAP=1。`&` は ENOMOTO_MIP_CUTOBS=1、`=` は =2 (`0&`・`0=` は OBJUB なし)。
"""
import collections, json, os, random, re, subprocess, sys, tempfile
import numpy as np, highspy
from concurrent.futures import ThreadPoolExecutor
N = int(sys.argv[1]); seed0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0
ARMS = (sys.argv[3] if len(sys.argv) > 3 else 'a,k,al,an,acn+,acnl+').split(','); TH = sys.argv[4] if len(sys.argv) > 4 else '1'
inf = highspy.kHighsInf; A = os.path.dirname(os.path.abspath(__file__))
env0 = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
env0.update(OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_LOG='1', ENOMOTO_MIP_THREADS=TH)


def gen(g):
    lo, up, it, rows = [0.0], [inf], [False], []      # 列 0 が z (最小化の向きで作る)
    def col(a, b, i=True): lo.append(float(a)); up.append(float(b)); it.append(i); return len(lo) - 1
    def row(r, a, b): rows.append(([(j, float(v)) for j, v in r], a, b))
    t = g.randrange(4); n = g.randint(4, 11) if g.random() < 0.6 else g.randint(12, 14); m = g.randint(2, 5)
    if t == 0:      # 割り当て、ときどき段取りつき
        p = [[g.randint(3, 40) for _ in range(m)] for _ in range(n)]; x = [[col(0, 1) for _ in range(m)] for _ in range(n)]
        for i in range(n): row([(v, 1) for v in x[i]], 1, 1)
        su = g.random() < 0.6; y = [col(0, 1) for _ in range(m)] if su else None; s = [g.randint(5, 30) for _ in range(m)]
        for k in range(m):
            row([(0, 1)] + [(x[i][k], -p[i][k]) for i in range(n)] + ([(y[k], -s[k])] if su else []), 0, inf)
            if su:
                for i in range(n): row([(y[k], 1), (x[i][k], -1)], 0, inf)
        if su and g.random() < 0.5: row([(v, 1) for v in y], -inf, m - 1)
    elif t == 1:    # 1 台の順序づけ
        n = min(n, 8); d = [g.randint(2, 15) for _ in range(n)]; r = [g.randint(0, 20) for _ in range(n)]; M = sum(d) + max(r); q = [g.randint(0, 15) for _ in range(n)]
        s = [col(r[i], M, g.random() < 0.3) for i in range(n)]
        for i in range(n): row([(0, 1), (s[i], -1)], d[i] + q[i], inf)
        for i in range(n):
            for j in range(i):
                b = col(0, 1); row([(s[i], 1), (s[j], -1), (b, -M)], d[j] - M, inf); row([(s[j], 1), (s[i], -1), (b, M)], d[i], inf)
    elif t == 2:    # waihi の形: z >= M (y - 1) + a x (箱を使えば z が中身を覆う)
        w = [g.randint(3, 25) for _ in range(n)]; x = [[col(0, 1) for _ in range(m)] for _ in range(n)]; M = sum(w)
        for i in range(n): row([(v, 1) for v in x[i]], 1, 1)
        for k in range(m):
            y = col(0, 1); row([(0, 1), (y, -M)] + [(x[i][k], -w[i]) for i in range(n)], -M, inf)
            row([(x[i][k], 1) for i in range(n)] + [(y, -n)], -inf, g.choice([0, 1]))
            row([(0, 1), (y, -g.randint(1, 20))], 0, inf)
    else:           # 乱数
        x = [col(0, g.choice([1, 1, 1, 3]), g.random() < 0.9) for _ in range(n)]
        for _ in range(g.randint(2, 5)): row([(0, 1)] + [(v, g.randint(-20, 30)) for v in x if g.random() < 0.7], g.randint(-20, 30), inf)
        for _ in range(g.randint(1, 4)):
            r = [(v, g.randint(1, 20)) for v in x if g.random() < 0.7] or [(x[0], 1)]; c = sum(a for _, a in r) * g.uniform(0.3, 0.7); row(r, *g.choice([(round(c), inf), (-inf, round(c)), (round(c) - 2, round(c) + 2)]))
    ints = [j for j in range(1, len(lo)) if it[j]]
    if g.random() < 0.3:                         # ほかの行 (実行不能も)
        r = [(j, g.randint(1, 9)) for j in ints if g.random() < 0.5] or [(ints[0], 1)]; c = sum(a * up[j] for j, a in r); row(r, c * g.uniform(0.1, 1.05), inf)
    if g.random() < 0.3:                         # 目的に効かない連続列でつなぐ
        c = col(0, 50, False); row([(c, 1)] + [(j, -g.randint(1, 5)) for j in g.sample(ints, min(3, len(ints)))], g.choice([0, -2]), inf); row([(0, 1), (c, -g.choice([0.5, 1, 2]))], -g.randint(0, 9), inf)
    if g.random() < 0.3: lo[0], up[0] = g.choice([(0, 30), (5, inf), (-inf, inf), (0, 1000)])
    sg = g.choice([1, 1, -1]); cost = g.choice([1, 1, 2, 0.5, 7]); mx = g.random() < 0.3; off = g.choice([0, 0, 13, -100.5])
    if sg < 0:                                   # z -> -z
        lo[0], up[0] = -up[0], -lo[0]; rows = [([(j, -v if j == 0 else v) for j, v in r], a, b) for r, a, b in rows]
    c = [0.0] * len(lo); c[0] = sg * cost
    if any('m' in a or 'p' in a for a in ARMS) and g.random() < 0.8:      # `m`・`p`: ほかの列にも費用 (ときどき z の費用を消す)
        for j in g.sample(range(1, len(lo)), g.randint(1, len(lo) - 1)):
            if lo[j] > -1e9 and up[j] < 1e9: c[j] = float(g.choice([1, 2, -1, 3, 0.5, -0.25, 7]))
        if g.random() < 0.3 and any(c[1:]): c[0] = 0.0
    if mx: c = [-v for v in c]
    return lo, up, c, it, rows, mx, off


def write(lp, f):
    lo, up, c, it, rows, mx, off = lp; h = highspy.Highs(); h.setOptionValue('output_flag', False)
    for j in range(len(lo)):
        h.addCol(c[j], lo[j], up[j], 0, np.array([], dtype=np.int32), np.array([]))
        if it[j]: h.changeColIntegrality(j, highspy.HighsVarType.kInteger)
    for r, a, b in rows:
        d = collections.OrderedDict()
        for j, v in r: d[j] = d.get(j, 0.0) + v
        h.addRow(a, b, len(d), np.array(list(d), dtype=np.int32), np.array(list(d.values())))
    if mx: h.changeObjectiveSense(highspy.ObjSense.kMaximize)
    h.changeObjectiveOffset(off); h.writeModel(f)
    h.setOptionValue('threads', 1); h.setOptionValue('mip_rel_gap', 0.0); h.setOptionValue('time_limit', 20.0); h.run()
    return h.modelStatusToString(h.getModelStatus()), h.getInfo().objective_function_value


def go(f, a):
    e = dict(env0)
    if a: e['ENOMOTO_MIP_OBJUB'] = a.strip('+~!^&%=')
    if '+' in a: e['ENOMOTO_T_MIP_OBJUB_C_ALL'] = '1'
    if '~' in a: e['ENOMOTO_MIP_FJ'] = '0'
    if '!' in a: e['ENOMOTO_MIP_IMPLBTOL'] = '1'
    if '^' in a: e['ENOMOTO_MIP_TICKPAR'] = 'abc'
    if '&' in a: e['ENOMOTO_MIP_CUTOBS'] = '1'
    if '%' in a: e['ENOMOTO_MIP_STARTMAP'] = '1'
    if '=' in a: e['ENOMOTO_MIP_CUTOBS'] = '2'
    try: r = subprocess.run([sys.executable, A + '/../sumfold_20261225/bounds.py', '--one', f, '15', '0'], env=e, capture_output=True, text=True, timeout=200)
    except subprocess.TimeoutExpired: return dict(status='hang'), {}
    t = r.stdout + r.stderr; j = [l for l in t.splitlines() if l.startswith('{"sense"')]
    k = {w: len(re.findall(p, t)) for w, p in dict(f='OBJUB f: solution.*its value', again='OBJUB: solution.*presolving again', lm='OBJUB 3: ', lm_ok=r'OBJUB 3: (?!.*no solution)', c='OBJUB c: .*; restart', o='OBJUB o: solving again', rst='OBJUB: restart|OBJUB p: restart', p='OBJUB p: the solution value|OBJUB p: restart [0-9]+: [1-9]', ci=r'CUTOBS: children cut', smap='STARTMAP.*kept', still='STARTMAP.*still', hide='bound in the LP is|OBJUB m: [1-9]', kept='OBJUB m: 0').items()}
    return (dict(status='crash', err=t[-400:]) if 'panicked' in t or not j else json.loads(j[-1])), k


def one(s):
    g = random.Random(s * 7919 + 5); out = []
    with tempfile.TemporaryDirectory() as d:
        f = d + '/a.mps'; h = write(gen(g), f)
        for a in ARMS:
            r, k = go(f, a); z = h[1]; b = r.get('best_bound'); tol = 1e-6 * (1 + abs(z)); sg = -1 if r.get('sense') == 'maximize' else 1
            ok = h[0] == 'Optimal' and r['status'] == 'optimal' and abs(r['objective'] - z) <= 1.1e-4 * (1 + abs(z)) and (b is None or sg * (b - z) <= tol) or h[0] == 'Infeasible' and r['status'] == 'infeasible' or h[0] not in ('Optimal', 'Infeasible')
            if r['status'] == 'time_limit' and h[0] == 'Optimal':     # 時間切れは、解と下界が最適値を挟んでいればよい
                k['tl'] = 1; ok = sg * (b - z) <= tol and (r['objective'] is None or sg * (r['objective'] - z) >= -1e-4 * (1 + abs(z)))
            if TH == '1' and s % 3 == 0:      # 1T は同じ走りをもう 1 回して、ノード数・LP の反復・値がまったく同じか
                r2 = go(f, a)[0]; q = lambda r: [r.get(w) for w in ('status', 'objective', 'best_bound', 'nodes', 'lp_iterations', 'root_bound')]
                k['rep'] = 1; k['diff'] = q(r) != q(r2) and 'time_limit' not in (r['status'], r2['status'])
                if k['diff']: print('違い 種', s, a, q(r), q(r2), flush=True)
            out.append((s, a, ok, h, r, k))
            if not ok: subprocess.run(['cp', f, f'/tmp/objub_bad_{s}.mps'])
    return out


if __name__ == '__main__':
    bad = 0; C = collections.Counter(); st = collections.Counter()
    with ThreadPoolExecutor(4 if TH == '1' else 2) as ex:
        for o in ex.map(one, range(seed0, seed0 + N)):
            for s, a, ok, h, r, k in o:
                st[h[0]] += 1
                for w, v in k.items(): C[a, w] += v > 0
                if not ok: bad += 1; print('BAD 種', s, a, h, {q: r.get(q) for q in ('status', 'objective', 'best_bound', 'err')}, flush=True)
    print(f'{N} 問 × {len(ARMS)} 腕 ({TH}T)、食い違い {bad}、HiGHS の状態 {dict(st)}')
    for a in ARMS: print(' ', a or '(札なし)', {w: C[a, w] for w in ('f', 'again', 'lm', 'lm_ok', 'c', 'o', 'rst', 'ci', 'smap', 'still', 'hide', 'kept', 'p', 'tl', 'rep', 'diff')})
