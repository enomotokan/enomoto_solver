"""fuzz: python3 wfz.py 種類 開始の種 問題数 スレッド数 [1 プロセスの問題数 (既定 20)] > 結果.jsonl (種類は wone2.py と同じ)
当方は 1 プロセスで B 問ずつ続けて解き、食い違った種は 1 問 1 プロセスでも解き直す (答えが違えば carry: 求解をまたいだ持ち越し)。
返した点はどの種も、行ごとの破れ ÷ (1e-6 + 8ε Σ|a x|) を有理数で計算し、最大が 1 を越えれば badpt として出す (SWEEP-BRANCH の conscan.py と同じ数え)。
親で問題を作って比べ先を求め (wide は lp_fuzz_wide の highs 2 通り、small は fuzz_smallcoef の作った点 x0 と HiGHS の点のうち行を 1e-9 で満たすものの最良)、
当方は種ごとに wone2.py を別のプロセスで解く。食い違った種だけを 1 行の JSON で出す (状態・値・比べ先)。最後に集計の行 (kind=summary)。
札 (ENOMOTO_*) は環境変数に付けても外して解く。札を付けて解くときは WFZ_ENV="ENOMOTO_T_X=1 ENOMOTO_T_Y=0" で渡す。渡した札は集計の行の env に、
外した札は dropped に出る (外したことに気づかず、同じ設定どうしを比べた誤りが 2 回あった。analysis/widecoef_20261224 の 68 節)
食い違いの仕分け (誤答か許容の境目か) は、必ず厳密に解いて (wide は wclass.py) から決める"""
import json, os, subprocess, sys, time
from fractions import Fraction as F
kind, s0, N, th = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
D = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(D, 'wone2.py')
Q = {'wide': '/home/user/enomoto_solver/scripts/lp_fuzz_wide.py', 'small': '/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'}[kind]
g = {'__name__': 'x', '__file__': Q}; exec(compile(open(Q).read().split('\nif len(sys.argv) > 3:')[0], Q, 'exec'), g)  # fuzz_smallcoef は終わりの本体を __name__ で守っていないので切る
base = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
knobs = dict(a.split('=', 1) for a in os.environ.get('WFZ_ENV', '').split()); dropped = sorted(k for k in os.environ if k.startswith('ENOMOTO_'))
if dropped: print('wfz: 外した札 (渡すなら WFZ_ENV):', *dropped, file=sys.stderr)
B = int(sys.argv[5]) if len(sys.argv) > 5 else 20
env = {**base, 'ENOMOTO_MIP_THREADS': th, 'OPENBLAS_NUM_THREADS': '1', **({'ENOMOTO_MIP_REL_GAP': '1e-9'} if kind == 'small' else {}), **knobs}
def ours(seeds):
    """seeds を 1 つのプロセスで解く。種 → 結果"""
    try:
        r = subprocess.run([sys.executable, W, kind, *map(str, seeds)], env=env, capture_output=True, text=True, cwd='/', timeout=60 + 60 * len(seeds))
        out = {json.loads(l)['seed']: json.loads(l) for l in r.stdout.splitlines() if l.startswith('{')}
        return {s: out.get(s, {'status': f'crash rc={r.returncode}', 'obj': None}) for s in seeds}
    except subprocess.TimeoutExpired:
        return {s: {'status': 'hang', 'obj': None} for s in seeds}
def refs_of(s):
    if kind == 'wide':
        p = g['gen'](s, True); return [v for v in (g['highs'](p, False), g['highs'](p, True)) if v is not None]
    lp, x0 = g['gen'](s, True); obj = lambda x: sum(a * b for a, b in zip(lp[2], x))
    _, _, hx = g['highs'](lp, True); hx = hx and [round(v) if i else v for v, i in zip(hx, lp[3])]
    return [min([obj(x) for x in (x0, hx) if x and g['feasible'](lp, x, 1e-9)] or [obj(x0)])]
def ratio(s, x):
    """返した点 x の、行ごとの破れ ÷ (1e-6 + 8ε Σ|a x|) の最大 (有理数で計算)"""
    if kind == 'wide':
        lo, up, it, c, R = g['gen'](s, True); rows = R
    else:
        lp, _ = g['gen'](s, True); rows = list(zip(lp[4], lp[5], lp[6])) if len(lp) > 6 else None
        if rows is None: return None
    inf = float('inf'); w, rhs = 0.0, 0.0
    for t, a, b in rows:
        act = sum(F(v) * F(x[j]) for j, v in t); W = F(1, 10**6) + 8 * F(2) ** -52 * sum(abs(F(v) * F(x[j])) for j, v in t)
        d = max(F(a) - act if a > -inf else F(0), act - F(b) if b < inf else F(0))
        if float(d / W) > w:
            w, rhs = float(d / W), (a if a > -inf and act < F(a) else b)
    return w, rhs
def bad_kind(rt, rhs):
    """幅を越えた点の区分 (SWEEP-BRANCH の頼み、2026-12-27。捨てずに分けて数える): 比 1.05 以下 = rowsum (倍精度の行の和の丸め 1 つ分ほど)、
    一番破れた行の右辺の絶対値が 1000 以下 = relterm (is_feasible が右辺 1000 以下の行に認める相対 1e-9 の項の内側)、ほか = real"""
    return 'rowsum' if rt <= 1.05 else 'relterm' if abs(rhs) <= 1000 else 'real'
def good(q, refs):
    st, ob = q['status'], q['obj']
    return st == 'optimal' and bool(refs) and any(abs(ob - v) <= 1e-6 * (1 + abs(v)) for v in refs)
cnt = {'n': 0, 'ok': 0, 'flag': 0, 'carry': 0, 'badpt': 0, 'rowsum': 0, 'relterm': 0, 'real': 0}; t0 = time.time()
for b0 in range(s0, s0 + N, B):
    seeds = list(range(b0, min(b0 + B, s0 + N))); res = ours(seeds)
    for s in seeds:
        q = res[s]; refs = refs_of(s); cnt['n'] += 1
        rt, rhs = (ratio(s, q['x']) or (None, None)) if q.get('x') else (None, None)
        if rt is not None and rt > 1:
            cnt['badpt'] += 1; bk = bad_kind(rt, rhs); cnt[bk] += 1
            print(json.dumps({'kind': kind, 'th': int(th), 'seed': s, 'badpt': rt, 'bad_kind': bk, 'rhs': rhs, 'status': q['status'], 'obj': q['obj'], 'refs': refs}), flush=True)
        if good(q, refs):
            cnt['ok'] += 1
            continue
        cnt['flag'] += 1
        q1 = ours([s])[s]; carry = (q1['status'], q1['obj']) != (q['status'], q['obj'])
        cnt['carry'] += carry
        print(json.dumps({'kind': kind, 'th': int(th), 'seed': s, 'status': q['status'], 'obj': q['obj'], 'single': [q1['status'], q1['obj']], 'carry': carry, 'refs': refs}), flush=True)
print(json.dumps({'kind': 'summary', 'type': kind, 'th': int(th), 'from': s0, 'n': cnt['n'], 'ok': cnt['ok'], 'flag': cnt['flag'], 'carry': cnt['carry'], 'badpt': cnt['badpt'], 'rowsum': cnt['rowsum'], 'relterm': cnt['relterm'], 'real': cnt['real'], 'secs': round(time.time() - t0), 'env': knobs, 'dropped': dropped}), flush=True)
