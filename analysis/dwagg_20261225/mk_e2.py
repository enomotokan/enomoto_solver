"""文字 e の直し (最初の番・木の重みの数え・両方止まったら 1) の後の測り直し (v27)。順は mk_e.py と同じく回す。"""
import json
A={'def':'0','hc':'1vhc','e':'1vhce'}; J=[]
def add(P,t,S,arms,tl=300):
    for s in S:
        for i,p in enumerate(P):
            r=(s+i)%len(arms); J.extend([p,s,tl,t,k,{'ENOMOTO_MIP_DWBOUND':A[k]}] for k in arms[r:]+arms[:r])
add(['noswot','neos-911970'],4,(1,2,3,4,5,6),['def','hc','e'])
add(['noswot','neos-911970'],1,(1,2,3),['def','e'])
add(['mcsched'],4,(1,2,3),['def','e'])
add(['mcsched'],1,(1,2,3),['def','e'],600)
add(['brazil3'],4,(1,2,3),['def','hc','e'])
add(['cvs16r128-89'],4,(1,2,3),['hc','e'])
add(['neos-3988577-wolgan'],4,(1,2,3),['e'])
add(['brazil3','cvs16r128-89','nursesched-medium-hint03'],1,(1,),['hc','e'])
add(['neos-1456979'],4,(1,2,3),['def','e'])
json.dump(J,open('jobs_e2.json','w'),indent=0); print(len(J))
