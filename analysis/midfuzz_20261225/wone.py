"""lp_fuzz_wide の種を当方で 1 回だけ解いて 1 行の JSON を出す (札は環境変数で。解き手は札を一度読んで覚えるので、札ごとに別のプロセスで呼ぶ): python3 wone.py 種"""
import json, sys
Q = '/home/user/enomoto_solver/scripts/lp_fuzz_wide.py'; g = {'__name__': 'x', '__file__': Q}; exec(compile(open(Q).read(), Q, 'exec'), g)
s = int(sys.argv[1]); p = g['gen'](s, True); st, ob, x = g['ours'](p)
print(json.dumps({'seed': s, 'status': st, 'obj': ob, 'x': x}))
