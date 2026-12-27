"""fuzz の種を当方で 1 回だけ解いて 1 行の JSON を出す (1 問 1 プロセス。札・スレッド数は環境変数で): python3 wone2.py 種類 種
種類: wide = scripts/lp_fuzz_wide.py の mip、small = analysis/highsfix_20261211/fuzz_smallcoef.py (どちらもその台本の ours で解く)"""
import json, sys
kind, s = sys.argv[1], int(sys.argv[2])
Q = {'wide': '/home/user/enomoto_solver/scripts/lp_fuzz_wide.py', 'small': '/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'}[kind]
g = {'__name__': 'x', '__file__': Q}; exec(compile(open(Q).read(), Q, 'exec'), g)
if kind == 'wide':
    st, ob, x = g['ours'](g['gen'](s, True))
else:
    lp, _ = g['gen'](s, True); st, ob, x = g['ours'](lp, 30.0)
print(json.dumps({'seed': s, 'status': st, 'obj': ob, 'x': x}))
