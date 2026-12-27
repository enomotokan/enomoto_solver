"""cross.py 種の始め 終わり: 種ごとに区切りを stderr へ出して解く (前処理のすれ違いの数え。診断版 libt)"""
import sys, os
a,b=int(sys.argv[1]),int(sys.argv[2]); sys.argv=['x']; S='/tmp/claude-0/s/690987479085/scratchpad'; exec(open(S+'/bf/fixint.py').read())
for s in range(a,b):
    sys.stderr.flush(); os.write(2,f'\nSEED {s}\n'.encode())
    p=g['gen'](s,True); r=g['ours'](p); os.write(2,f'\nRES {s} {r[:2]}\n'.encode())
