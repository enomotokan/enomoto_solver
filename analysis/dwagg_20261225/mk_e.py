"""文字 e の計測の表 (v25)。解ける問題は 切・1vhc・1vhce の 3 腕、解けない問題は 1vhc・1vhce の 2 腕。腕の順は問題・種ごとに回す。"""
import json
A={'def':'0','hc':'1vhc','e':'1vhce'}; J=[]
def add(P,t,S,arms,tl=300):
    for s in S:
        for i,p in enumerate(P):
            r=(s+i)%len(arms); J.extend([p,s,tl,t,k,{'ENOMOTO_MIP_DWBOUND':A[k]}] for k in arms[r:]+arms[:r])
Q=['noswot','neos-911970']
for t in (1,4): add(Q,t,(1,2,3),['def','hc','e'])
add(['mcsched'],4,(1,2,3),['def','hc','e'])
add(['mcsched'],1,(1,2,3),['def','e'],600)
add(['neos-3988577-wolgan','brazil3'],4,(1,2,3),['hc','e'])
add(['neos-3627168-kasai','rout'],1,(1,2,3),['def','e'])
add(['brazil3','cvs16r128-89','nursesched-medium-hint03'],1,(1,),['hc','e'])
add(['cvs16r128-89'],4,(1,2,3),['hc','e'])
json.dump(J,open('jobs_e.json','w'),indent=0); print(len(J))
