"""伺いの表の計測 (版 v29 = 先端 58a260405d、既定に TICKPAR=abc・LCGCREEP 入り)。既定 (def) と 1vhce (e)。
1. e の調整に使っていない 13 問、1T・4T、種 1。2. 調整に使った 4 問、1T・4T、種 1〜3 (表では分ける)。mcsched 1T は 600 秒。"""
import json
A={'def':'0','e':'1vhce'}; J=[]
def add(P,t,s,tl=300):
    for i,p in enumerate(P):
        k=['def','e']; k=k if (s+i)%2 else k[::-1]; J.extend([p,s,tl,t,x,{'ENOMOTO_MIP_DWBOUND':A[x]}] for x in k)
P=[p for p in dict.fromkeys(j[0] for j in json.load(open('jobs_harm.json'))) if p!='mcsched']
for t in (1,4): add(P,t,1)
# 種 1 で遅い・悪い問題に種 2・3
for s in (2,3): add(['nursesched-medium-hint03','dws008-01','tr12-30'],1,s); add(['neos-3402294-bobin','graphdraw-domain','nursesched-medium-hint03','tr12-30'],4,s)
for s in (1,2,3):
    for t in (1,4): add(['noswot','neos-911970','brazil3'],t,s); add(['mcsched'],t,s,600 if t==1 else 300)
json.dump(J,open('jobs_e5.json','w'),indent=0); print(len(P),len(J))
