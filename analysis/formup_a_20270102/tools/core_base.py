"""芯の一般形の対照: 同じ HiGHS (1 スレッド)・同じ前処理の後の問題で、元と「芯 + 埋め直し」の秒を種ごとに比べる: python3 core_base.py 問題 形 種 秒 → $W/w/cgb.jsonl"""
import core_gen as G, sys, os, json, time, highspy
from core_gen import *
p,k,s,TL=sys.argv[1],sys.argv[2],int(sys.argv[3]),float(sys.argv[4])
class H(highspy.Highs):
    def __init__(self): super().__init__(); self.setOptionValue('random_seed',s)
g=load(p); a=lp(g,tl=60.)
if len(a[4])!=g['A'].shape[0]: a=lp(g,solver='simplex',tl=60.,pre='off')
S=sets(g,a[4])[0][k]; highspy.Highs=H
t=time.time(); b=run(g,TL); t=time.time()-t; d=loop(g,S,TL)
r=dict(p=p,k=k,s=s,orig=[b[0],b[1],b[3],round(t,1)],core=d); open(f'{W}/w/cgb.jsonl','a').write(json.dumps(r)+'\n'); print(json.dumps(r),flush=True)
