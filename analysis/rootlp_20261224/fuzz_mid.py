"""解いている途中の切り替え (`CRASH=atf`) の検査: 行が 200〜900 の固定費用の輸送問題を作り、既定と根の LP の値・最適値を突き合わせる。
python3 fuzz_mid.py <問題の数> <スレッド> <python の置き場> <作業の置き場> (リポジトリの根で)"""
import json, os, random, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
N, T, PP, W = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]; os.makedirs(W, exist_ok=True)
def gen(s, f):
    g = random.Random(s); m, n = g.randint(6, 14), g.randint(20, 60); d = [g.randint(5, 30) for _ in range(n)]; cap = [int(sum(d) * g.uniform(.15, .5)) + 1 for _ in range(m)]
    if sum(cap) < sum(d): cap[0] += sum(d) - sum(cap)
    arcs = [(i, j) for i in range(m) for j in range(n)]
    o = ['NAME F', 'ROWS', ' N C'] + [f' L S{i}' for i in range(m)] + [f' G D{j}' for j in range(n)] + [f' L V{i}_{j}' for i, j in arcs] + ['COLUMNS']
    for i, j in arcs: o += [f' X{i}_{j} C {g.randint(1, 9)}', f' X{i}_{j} S{i} 1', f' X{i}_{j} D{j} 1', f' X{i}_{j} V{i}_{j} 1']
    o.append(" M1 'MARKER' 'INTORG'")
    for i, j in arcs: o += [f' Y{i}_{j} C {g.randint(5, 80)}', f' Y{i}_{j} V{i}_{j} -{min(d[j], cap[i])}']
    o += [" M2 'MARKER' 'INTEND'", 'RHS'] + [f' R S{i} {cap[i]}' for i in range(m)] + [f' R D{j} {d[j]}' for j in range(n)] + ['BOUNDS'] + [f' UP B Y{i}_{j} 1' for i, j in arcs] + ['ENDATA']
    open(f, 'w').write('\n'.join(o) + '\n')
def run(f, v):
    e = {k: x for k, x in os.environ.items() if not k.startswith('ENOMOTO_')}
    e.update(PYTHONPATH=PP, OPENBLAS_NUM_THREADS='1', ENOMOTO_MIP_THREADS=T, ENOMOTO_MIP_LOG='1', ENOMOTO_MIP_ROOTLP_CRASH=v)
    p = subprocess.run([sys.executable, 'scripts/run_miplib_benchmark.py', '--worker-ours', f, '--time-limit', '15', '--threads', T], env=e, capture_output=True, text=True)
    return json.loads(p.stdout.strip().splitlines()[-1]), [int(x) for x in re.findall(r'CRASH fired.*? after (\d+) iter', p.stderr)], p.stderr.count('panicked')
def one(s):
    f = f'{W}/f{s}.mps'; gen(s, f); a, _, pa = run(f, '0'); b, h, pb = run(f, 'atf'); os.remove(f)
    x, y = a.get('root_lp_value'), b.get('root_lp_value'); e = pa + pb
    if x is not None and y is not None and abs(x - y) > 1e-6 * max(1, abs(x)): e += 1
    # 下界は相手の解を越えない。どちらも最適なら値も一致
    for p, q in ((a, b), (b, a)):
        if q.get('objective') is not None and p.get('bound') is not None and p['bound'] > q['objective'] + 1e-5 * max(1, abs(q['objective'])): e += 1
    if e: print('BAD', s, a, b)
    return e > 0, len(h), sum(k > 0 for k in h), x is not None and y is not None, a['status'] == b['status'] == 'optimal'
with ThreadPoolExecutor(4 if T == '1' else 1) as ex: R = list(ex.map(one, range(N)))
print(f'{T}T: bad {sum(r[0] for r in R)} of {N}、発火 {sum(r[1] for r in R)} (反復の途中 {sum(r[2] for r in R)})、根の LP の値を比べた {sum(r[3] for r in R)}、両方最適 {sum(r[4] for r in R)}')
