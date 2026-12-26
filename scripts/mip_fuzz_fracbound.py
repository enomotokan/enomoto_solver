"""試作 ENOMOTO_MIP_IMPLBTOL の fuzz: 値が 100〜1e5 の境界に本物の端数 (1e-3〜1e-6) を持つ連続列で、目的がその端数で得をする小さな MIP。
    python scripts/mip_fuzz_fracbound.py 問題数 [開始の種] [腕 (カンマ区切り、0 か 1)] [スレッド数 (なければ FUZZ_THREADS、1)]
(analysis/objub_20261226 の 9.1 節)
小さい整数列の全部の組を調べ、列 z の最適値を有理数で厳密に出して、当方の値・下界と比べる (z は 1 本なので、整数を決めれば境界の計算だけで済む)。
絶対の誤差で見る: 端数の 2 割より大きくずれたら「端数を切った」と数える (相対 1e-6 の普通の判定では見えない)。"""
import itertools, json, os, random, subprocess, sys, tempfile, collections
from fractions import Fraction as F
from concurrent.futures import ThreadPoolExecutor
N = int(sys.argv[1]); s0 = int(sys.argv[2]) if len(sys.argv) > 2 else 0; ARMS = (sys.argv[3] if len(sys.argv) > 3 else '0,1').split(','); TH = sys.argv[4] if len(sys.argv) > 4 else os.environ.get('FUZZ_THREADS', '1')
A = os.path.dirname(os.path.abspath(__file__)); env0 = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
env0.update(OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_LOG='1', ENOMOTO_MIP_IMPLBTOL_LOG='1', ENOMOTO_MIP_THREADS=TH)

C = collections.Counter()


def gen(s):
    g = random.Random(f'fb{s}'); n = g.randint(8, 13); base = g.choice([100, 999, 1000, 5000, 9999, 20000, 99999, 100000]) + g.choice([0, 0, g.randint(0, 50)])
    d = F(g.randint(1, 9), 10 ** g.randint(3, 6)); sg = g.choice([1, -1])
    if g.random() < 0.3: base = g.choice([999, 9999, 99999, 1023, 54321]); d = F(base + 1, 10 ** 9)      # 緩める幅とちょうど同じ大きさの端数 (偶然の一致)
    bd = F(base) + sg * d
    # z >= Σ a x + b の行が数本。最小化で z は下限 (端数) か行の値で決まる。mx なら z <= の行で最大化
    mx = g.random() < 0.5; t = g.randint(1, 6)      # 重さは境界の近くで競り合うように小さい刻みで
    w = [max(1, base // n + g.randint(-t * 3, t * 3)) for _ in range(n)] if g.random() < 0.6 else [g.randint(1, max(2, 3 * base // n)) for _ in range(n)]; K = g.randint(1, 3)
    grp = [g.randrange(K) for _ in range(n)]
    rows = [([w[i] if grp[i] == k else (g.randint(0, w[i]) if g.random() < 0.3 else 0) for i in range(n)], g.randint(-5, 5)) for k in range(K)]
    side = [([g.randint(1, 9) for _ in range(n)], g.randint(5, 5 * n)) for _ in range(g.randint(1, 2))]   # Σ >= (最小化) / <= (最大化)
    c = [g.choice([0, 0, 0, g.randint(1, 20)]) for _ in range(n)]      # x の費用
    where = g.choice(['bound', 'row', 'scaled', 'coef'])               # 端数を置く所: 境界・1 列の行・3 倍した行・整数列つきの行
    off = g.choice([0, -base, -base])      # 目的の定数で値を打ち消す (刈る余裕は目的値に比例するので、ここで初めて端数が見える)
    return dict(off=off, n=n, bd=bd, mx=mx, rows=rows, side=side, c=c, where=where, d=d)


def plant(s):
    """ちょうど等分できる重さを 2〜4 台に分ける最小最大。答えは作った分け方の値 (境界の端数) と分かっている。暫定解は 1 だけ悪い所で止まりやすいので、
    z を整数と取り違えると、次の格子点 (端数の下) に届かないと見て本当の最適解の部分木を刈る"""
    g = random.Random(f'pl{s}'); K = g.randint(2, 4); m = g.randint(3, 6); base = g.choice([999, 1000, 5000, 9999, 20000, 99999, 100000]); cp = g.random() < 0.3
    d = F(base + 1, 10 ** 9) * g.choice([1, 1, 2]) if cp else F(g.randint(1, 9), 10 ** g.randint(3, 6)); w = []
    for _ in range(K):
        c = sorted(g.sample(range(base // (4 * m), base - base // (4 * m)), m - 1)); w += [b - a for a, b in zip([0] + c, c + [base])]
    g.shuffle(w); mx = g.random() < 0.5; off = g.choice([0, -base, -base, -base])
    # 最大化は「一番軽い山を重く」 (z <= 山の和、z <= base - d)。最小化は z >= base + d
    bd = F(base) - d if mx else F(base) + d; n = len(w); rows = [([w[i] if v // n == k else 0 for v in range(n * K) for i in [v % n]], 0) for k in range(K)]
    return dict(off=off, n=n * K, bd=bd, mx=mx, rows=rows, side=[], eq=[[v for v in range(n * K) if v % n == i] for i in range(n)], c=[0] * (n * K), where=g.choice(['bound', 'row', 'scaled']), d=d, z=bd + off)


def exact(p):
    if 'z' in p: return p['z']
    best = None
    for x in itertools.product((0, 1), repeat=p['n']):
        if any((sum(a * v for a, v in zip(r, x)) < b) if not p['mx'] else (sum(a * v for a, v in zip(r, x)) > b) for r, b in p['side']): continue
        v = [F(sum(a * t for a, t in zip(r, x)) + b) for r, b in p['rows']]; ex = F(sum(a * t for a, t in zip(p['c'], x)))
        if p['mx']: z = min(v + [p['bd']]); o = z - ex
        else: z = max(v + [p['bd']]); o = z + ex
        if best is None or (o > best if p['mx'] else o < best): best = o
    return None if best is None else best + p['off']


def write(p, f):
    n = p['n']; L = ['NAME f', 'OBJSENSE', ' MAX' if p['mx'] else ' MIN', 'ROWS', ' N obj']; ty = 'L' if p['mx'] else 'G'; R = []; T = []
    for r, b in p['rows']: R.append((ty, {0: F(1), **{i + 1: F(-a) for i, a in enumerate(r) if a}}, F(b)))
    for r, b in p['side']: R.append((ty, {i + 1: F(a) for i, a in enumerate(r)}, F(b)))
    for q in p.get('eq', []): R.append(('E', {i + 1: F(1) for i in q}, F(1)))
    if p['where'] == 'row': R.append((ty, {0: F(1)}, p['bd']))
    if p['where'] == 'scaled': R.append((ty, {0: F(4)}, 4 * p['bd']))
    if p['where'] == 'coef': R.append((ty, {0: F(1), 1: F(-3 if p['mx'] else 3)}, p['bd'])); R.append((ty, {0: F(1), 1: F(3 if p['mx'] else -3)}, p['bd']))
    L += [f' {t} r{i}' for i, (t, _, _) in enumerate(R)] + ['COLUMNS', f' z obj 1']
    L += [f' z r{i} {float(r[0])!r}' for i, (_, r, _) in enumerate(R) if 0 in r] + [" M 'MARKER' 'INTORG'"]
    for j in range(1, n + 1):
        if p['c'][j - 1]: L.append(f" x{j} obj {(-1 if p['mx'] else 1) * p['c'][j - 1]}")
        L += [f' x{j} r{i} {float(r[j])!r}' for i, (_, r, _) in enumerate(R) if j in r]
    L += [" M 'MARKER' 'INTEND'", 'RHS', f" R obj {-p['off']}"] + [f' R r{i} {float(b)!r}' for i, (_, _, b) in enumerate(R) if b] + ['BOUNDS']
    if p['where'] == 'bound': L.append(f" {'UP' if p['mx'] else 'LO'} B z {float(p['bd'])!r}")
    if p['mx']: L.append(' MI B z') if p['where'] != 'bound' else L.insert(len(L) - 1, ' MI B z')
    L += [f' UP B x{j} 1' for j in range(1, n + 1)] + ['ENDATA']; open(f, 'w').write('\n'.join(L) + '\n')


def one(s):
    p = (plant if s % 2 else gen)(s); z = exact(p); out = []
    if p['where'] == 'coef':        # 整数列つきの行は x1 で緩むので、厳密値も列挙し直す
        q = dict(p); b0 = p['bd']; best = None
        for x1 in (0, 1):
            # x1 = 1 なら片方の行が 3 きつくなる (最大化: z <= bd - 3、最小化: z >= bd + 3)
            q['bd'] = b0 + (-3 * x1 if p['mx'] else 3 * x1); q['side'] = p['side'] + [([1] + [0] * (p['n'] - 1), x1)]
            r2 = dict(q); vals = []
            for x in itertools.product((0, 1), repeat=p['n']):
                if x[0] != x1: continue
                if any((sum(a * v for a, v in zip(r, x)) < b) if not p['mx'] else (sum(a * v for a, v in zip(r, x)) > b) for r, b in p['side']): continue
                v = [F(sum(a * t for a, t in zip(r, x)) + b) for r, b in p['rows']]; ex = F(sum(a * t for a, t in zip(p['c'], x)))
                vals.append(min(v + [q['bd']]) - ex if p['mx'] else max(v + [q['bd']]) + ex)
            for o in vals:
                if best is None or (o > best if p['mx'] else o < best): best = o
        z = None if best is None else best + p['off']
    with tempfile.TemporaryDirectory() as d:
        write(p, d + '/a.mps')
        for a in ARMS:
            e = dict(env0, ENOMOTO_MIP_IMPLBTOL=a); r = subprocess.run([sys.executable, A + '/../analysis/sumfold_20261225/bounds.py', '--one', d + '/a.mps', '5', '0'], env=e, capture_output=True, text=True, timeout=120); t = r.stdout + r.stderr
            j = [l for l in t.splitlines() if l.startswith('{"sense"')]; r = json.loads(j[-1]) if j else dict(status='crash')
            if z is None: bad = r['status'] != 'infeasible'; cut = False
            else:
                tl = r['status'] == 'time_limit'; sg = -1 if p['mx'] else 1
                if tl: C[a, '時間切れ'] += 1
                bad = (r['objective'] is not None and sg * (r['objective'] - float(z)) < -1e-3 or sg * (r['best_bound'] - float(z)) > 1e-6 * (1 + abs(float(z)))) if tl else r['status'] != 'optimal' or abs(r['objective'] - float(z)) > 1.1e-4 * (1 + abs(float(z)))
                tol = max(0.2 * float(p['d']), 3e-6); cut = not bad and not tl and (abs(r['objective'] - float(z)) > tol or abs(r['best_bound'] - float(z)) > tol)
            out.append((s, a, p['where'], bad, cut, 'IMPLBTOL:' in t, z and float(z), r.get('objective'), r.get('best_bound'), float(p['d'])))
            if bad or cut: subprocess.run(['cp', d + '/a.mps', f'/tmp/fb_{s}.mps'])
    return out


shown = 0
with ThreadPoolExecutor(4 if TH == '1' else 1) as ex:
    for o in ex.map(one, range(s0, s0 + N)):
        for r in o:
            C[r[1], '問'] += 1; C[r[1], '誤り'] += r[3]; C[r[1], '端数を切った'] += r[4]; C[r[1], '働いた'] += r[5]; C[r[1], '端数が最適値に出る'] += r[6] is not None and r[6] != round(r[6])
            if (r[3] or r[4]) and shown < 8: shown += 1; print(r, flush=True)
for a in ARMS: print('bad', C[a, '誤り'] + C[a, '端数を切った'], 'IMPLBTOL', a, {k[1]: v for k, v in C.items() if k[0] == a})
sys.exit(any(C[a, k] for a in ARMS for k in ('誤り', '端数を切った')))
