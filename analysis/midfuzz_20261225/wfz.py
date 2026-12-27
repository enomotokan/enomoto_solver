"""1 問 1 プロセスの fuzz: python3 wfz.py 種類 開始の種 問題数 スレッド数 > 結果.jsonl (種類は wone2.py と同じ)
親で問題を作って比べ先を求め (wide は lp_fuzz_wide の highs 2 通り、small は fuzz_smallcoef の作った点 x0 と HiGHS の点のうち行を 1e-9 で満たすものの最良)、
当方は種ごとに wone2.py を別のプロセスで解く。食い違った種だけを 1 行の JSON で出す (状態・値・比べ先)。最後に集計の行 (kind=summary)。
食い違いの仕分け (誤答か許容の境目か) は、必ず厳密に解いて (wide は wclass.py) から決める"""
import json, os, subprocess, sys, time
kind, s0, N, th = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
D = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(D, 'wone2.py')
Q = {'wide': '/home/user/enomoto_solver/scripts/lp_fuzz_wide.py', 'small': '/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'}[kind]
g = {'__name__': 'x', '__file__': Q}; exec(compile(open(Q).read(), Q, 'exec'), g)
base = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
cnt = {'n': 0, 'ok': 0, 'flag': 0}; t0 = time.time()
for s in range(s0, s0 + N):
    if kind == 'wide':
        p = g['gen'](s, True); refs = [v for v in (g['highs'](p, False), g['highs'](p, True)) if v is not None]
    else:
        lp, x0 = g['gen'](s, True); obj = lambda x: sum(a * b for a, b in zip(lp[2], x))
        _, _, hx = g['highs'](lp, True); hx = hx and [round(v) if i else v for v, i in zip(hx, lp[3])]
        refs = [min([obj(x) for x in (x0, hx) if x and g['feasible'](lp, x, 1e-9)] or [obj(x0)])]
    try:
        r = subprocess.run([sys.executable, W, kind, str(s)], env={**base, 'ENOMOTO_MIP_THREADS': th, 'OPENBLAS_NUM_THREADS': '1', **({'ENOMOTO_MIP_REL_GAP': '1e-9'} if kind == 'small' else {})}, capture_output=True, text=True, cwd='/', timeout=200)
        j = [l for l in r.stdout.splitlines() if l.startswith('{')]; q = json.loads(j[-1]) if j else {'status': f'crash rc={r.returncode}', 'obj': None}
    except subprocess.TimeoutExpired:
        q = {'status': 'hang', 'obj': None}
    cnt['n'] += 1; st, ob = q['status'], q['obj']
    ok = st == 'optimal' and refs and any(abs(ob - v) <= 1e-6 * (1 + abs(v)) for v in refs)
    if kind == 'small' and st == 'infeasible':
        ok = False
    if ok:
        cnt['ok'] += 1
        continue
    cnt['flag'] += 1
    print(json.dumps({'kind': kind, 'th': int(th), 'seed': s, 'status': st, 'obj': ob, 'refs': refs}), flush=True)
print(json.dumps({'kind': 'summary', 'type': kind, 'th': int(th), 'from': s0, 'n': cnt['n'], 'ok': cnt['ok'], 'flag': cnt['flag'], 'secs': round(time.time() - t0)}), flush=True)
