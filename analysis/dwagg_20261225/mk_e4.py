"""文字 e (番ごとに半分の版、v27) を、調整に使っていない害の問題 (mk_harm.py の組から mcsched を除く) で既定と比べる。種 1。
先に 1T の brazil3・cvs16r128-89 で得が残るかを見る。遅い・悪い問題は後で種 2・3。"""
import json
A={'def':'0','hc':'1vhc','e':'1vhce'}; J=[]
def add(P,t,s,arms,tl=300):
    for i,p in enumerate(P):
        r=(s+i)%len(arms); J.extend([p,s,tl,t,k,{'ENOMOTO_MIP_DWBOUND':A[k]}] for k in arms[r:]+arms[:r])
P=[p for p in dict.fromkeys(j[0] for j in json.load(open('jobs_harm.json'))) if p!='mcsched']
add(['brazil3','cvs16r128-89'],1,1,['hc','e'])
add(P,1,1,['def','e']); add(P,4,1,['def','e'])
json.dump(J,open('jobs_e4.json','w'),indent=0); print(len(P),len(J))
