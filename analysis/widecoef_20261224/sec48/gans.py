"""gans.py 始め 終わり: lp_fuzz_wide の種ごとの答え (状態・値) を出す"""
import sys; A,B=int(sys.argv[1]),int(sys.argv[2]); sys.argv=['x']; S='/tmp/claude-0/s/690987479085/scratchpad'; exec(open(S+'/bf/fixint.py').read())
for s in range(A,B): r=g['ours'](g['gen'](s,True)); print('ANS',s,r[0],repr(r[1]),flush=True)
