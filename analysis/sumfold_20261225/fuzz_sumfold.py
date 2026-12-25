"""「和だけ整数」で畳んだ問題 (診断 ENOMOTO_MIP_SUMFOLD_DUMP) が緩和になっているかを、対称な乱数の小さな MIP で確かめる。

python analysis/sumfold_20261225/fuzz_sumfold.py 畳めて解のある問題の数 [開始の種]
問題の作り方は analysis/drcr_20261110/fuzz_fold.py と同じ (写し・反転・輸送)。元の形 (o)・前処理の後 (p) とそれぞれの畳んだ形 (of・pf) を
HiGHS で最適まで解き、of・pf の最適値 ≤ 元の最適値 (最小化)、p の最適値 = 元の最適値を見る。畳めた問題が指定の数になるまで続ける。
"""
import os, sys, tempfile, highspy
N = int(sys.argv[1]); seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../drcr_20261110/fuzz_fold.py')).read().split('\nN = int(sys.argv[1])')[0]
sys.argv = ['fuzz_fold.py', '0', '0', 'mip']
exec(src)


def solve(f):
    h = highspy.Highs(); h.setOptionValue('output_flag', False); h.setOptionValue('mip_rel_gap', 0.0); h.setOptionValue('mip_abs_gap', 0.0)
    h.readModel(f); h.run()
    s = h.modelStatusToString(h.getModelStatus())
    return s, (h.getInfo().objective_function_value if s == 'Optimal' else None)


d = tempfile.mkdtemp(); used = bad = 0; cnt = dict(of=0, pf=0, tight_of=0, tight_pf=0, infeas=0)
while used < N:
    lp = gen(seed); seed += 1; pre = f'{d}/q'
    for t in ('o', 'of', 'p', 'pf'):
        if os.path.exists(f'{pre}.{t}.mps'): os.remove(f'{pre}.{t}.mps')
    pid = os.fork()
    if pid == 0:
        os.environ['ENOMOTO_MIP_SUMFOLD_DUMP'] = pre; os.environ['ENOMOTO_MIP_THREADS'] = '1'
        os.dup2(os.open(os.devnull, os.O_WRONLY), 2); os.dup2(2, 1); ours(lp); os._exit(3)
    st = os.waitpid(pid, 0)[1]
    if not any(os.path.exists(f'{pre}.{t}.mps') for t in ('of', 'pf')): continue
    s, z = highs(lp)
    if s == 'Infeasible': cnt['infeas'] += 1; continue  # 解がなければ緩和は何でもよい
    used += 1; ref = solve(f'{pre}.o.mps')
    ok = s == ref[0] and (z is None or s != 'Optimal' or abs(z - ref[1]) <= 1e-6 * (1 + abs(z)))
    msg = [] if ok else [('o', ref)]
    for t in ('of', 'p', 'pf'):
        if not os.path.exists(f'{pre}.{t}.mps'): continue
        a, v = solve(f'{pre}.{t}.mps')
        if t != 'p': cnt[t] += 1
        if s != 'Optimal': continue  # 非有界
        tol = 1e-6 * (1 + abs(z))
        good = a == 'Unbounded' or a == 'Primal infeasible or unbounded' or v is not None and v <= z + tol
        if t == 'p': good = v is not None and abs(v - z) <= tol
        elif v is not None and abs(v - z) <= tol: cnt['tight_' + t] += 1
        if not good: msg.append((t, a, v))
    if msg:
        bad += 1
        print('BAD 種', seed - 1, s, z, msg, flush=True)
print('畳めて解のある問題', used, '種の終わり', seed, '食い違い', bad, cnt)
