"""rep.py 種 回数: 同じ種を何度も解いて (状態, 値を 8 桁に丸めたもの) の回数を出す"""
import sys; s,N=int(sys.argv[1]),int(sys.argv[2]); sys.argv=['x']; S='/tmp/claude-0/s/690987479085/scratchpad'; exec(open(S+'/bf/fixint.py').read())
from collections import Counter; p=g['gen'](s,True); C=Counter()
for _ in range(N): r=g['ours'](p); C[(r[0],r[1] and float('%.7g'%r[1]))]+=1
print('REP',s,dict(C))
