"""文字 e で「半分にするのは手間が 2 倍になるごと」にした版 (v28) の測り直し。先に得失の決め手 (brazil3・noswot・neos-911970 の 4T と mcsched)、後に残り。"""
import json
A={'def':'0','hc':'1vhc','e':'1vhce'}; J=[]
def add(P,t,S,arms,tl=300):
    for s in S:
        for i,p in enumerate(P):
            r=(s+i)%len(arms); J.extend([p,s,tl,t,k,{'ENOMOTO_MIP_DWBOUND':A[k]}] for k in arms[r:]+arms[:r])
add(['brazil3'],4,(1,2,3),['e'])
add(['noswot','neos-911970'],4,(1,2,3,4,5,6),['def','hc','e'])
add(['mcsched'],1,(1,2,3),['def','e'],600)
add(['mcsched'],4,(1,2,3),['def','e'])
add(['noswot','neos-911970'],1,(1,2,3),['def','e'])
add(['cvs16r128-89'],4,(1,2,3),['hc','e'])
add(['neos-3988577-wolgan'],4,(1,2,3),['e'])
add(['brazil3','cvs16r128-89','nursesched-medium-hint03'],1,(1,),['hc','e'])
add(['neos-1456979'],4,(1,2,3),['def','e'])
json.dump(J,open('jobs_e3.json','w'),indent=0); print(len(J))
