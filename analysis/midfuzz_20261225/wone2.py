"""fuzz の種を当方で解いて 1 種 1 行の JSON を出す (札・スレッド数は環境変数で): python3 wone2.py 種類 種...
種を複数渡すと 1 つのプロセスで続けて解く (求解をまたいだ値の持ち越しがないかの確かめにもなる。1 種だけなら 1 問 1 プロセス)
種類: wide = scripts/lp_fuzz_wide.py の mip、small = analysis/highsfix_20261211/fuzz_smallcoef.py (どちらもその台本の ours で解く)"""
import json, sys
kind = sys.argv[1]
Q = {'wide': '/home/user/enomoto_solver/scripts/lp_fuzz_wide.py', 'small': '/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'}[kind]
g = {'__name__': 'x', '__file__': Q}; exec(compile(open(Q).read().split('\nif len(sys.argv) > 3:')[0], Q, 'exec'), g)  # fuzz_smallcoef は終わりの本体を __name__ で守っていないので切る
for s in map(int, sys.argv[2:]):
    if kind == 'wide':
        st, ob, x = g['ours'](g['gen'](s, True))
    else:
        lp, _ = g['gen'](s, True); st, ob, x = g['ours'](lp, 30.0)
    print(json.dumps({'seed': s, 'status': st, 'obj': ob, 'x': x}), flush=True)
