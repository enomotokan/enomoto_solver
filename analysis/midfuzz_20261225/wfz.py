"""fuzz: python3 wfz.py 種類 開始の種 問題数 スレッド数 [1 プロセスの問題数 (既定 20)] > 結果.jsonl (種類は wone2.py と同じ)
当方は 1 プロセスで B 問ずつ続けて解き、食い違った種は 1 問 1 プロセスでも解き直す (答えが違えば carry: 求解をまたいだ持ち越し)。
親で問題を作って比べ先を求め (wide は lp_fuzz_wide の highs 2 通り、small は fuzz_smallcoef の作った点 x0 と HiGHS の点のうち行を 1e-9 で満たすものの最良)、
当方は種ごとに wone2.py を別のプロセスで解く。食い違った種だけを 1 行の JSON で出す (状態・値・比べ先)。最後に集計の行 (kind=summary)。
食い違いの仕分け (誤答か許容の境目か) は、必ず厳密に解いて (wide は wclass.py) から決める"""
import json, os, subprocess, sys, time
kind, s0, N, th = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
D = os.path.dirname(os.path.abspath(__file__)); W = os.path.join(D, 'wone2.py')
Q = {'wide': '/home/user/enomoto_solver/scripts/lp_fuzz_wide.py', 'small': '/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'}[kind]
g = {'__name__': 'x', '__file__': Q}; exec(compile(open(Q).read().split('\nif len(sys.argv) > 3:')[0], Q, 'exec'), g)  # fuzz_smallcoef は終わりの本体を __name__ で守っていないので切る
base = {k: v for k, v in os.environ.items() if not k.startswith('ENOMOTO_')}
B = int(sys.argv[5]) if len(sys.argv) > 5 else 20
env = {**base, 'ENOMOTO_MIP_THREADS': th, 'OPENBLAS_NUM_THREADS': '1', **({'ENOMOTO_MIP_REL_GAP': '1e-9'} if kind == 'small' else {})}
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
def good(q, refs):
    st, ob = q['status'], q['obj']
    return st == 'optimal' and bool(refs) and any(abs(ob - v) <= 1e-6 * (1 + abs(v)) for v in refs)
cnt = {'n': 0, 'ok': 0, 'flag': 0, 'carry': 0}; t0 = time.time()
for b0 in range(s0, s0 + N, B):
    seeds = list(range(b0, min(b0 + B, s0 + N))); res = ours(seeds)
    for s in seeds:
        q = res[s]; refs = refs_of(s); cnt['n'] += 1
        if good(q, refs):
            cnt['ok'] += 1
            continue
        cnt['flag'] += 1
        q1 = ours([s])[s]; carry = (q1['status'], q1['obj']) != (q['status'], q['obj'])
        cnt['carry'] += carry
        print(json.dumps({'kind': kind, 'th': int(th), 'seed': s, 'status': q['status'], 'obj': q['obj'], 'single': [q1['status'], q1['obj']], 'carry': carry, 'refs': refs}), flush=True)
print(json.dumps({'kind': 'summary', 'type': kind, 'th': int(th), 'from': s0, 'n': cnt['n'], 'ok': cnt['ok'], 'flag': cnt['flag'], 'carry': cnt['carry'], 'secs': round(time.time() - t0)}), flush=True)
