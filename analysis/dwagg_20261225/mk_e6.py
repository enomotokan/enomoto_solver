"""P58 でブロックの見つかる 10 問 (scan58.jsonl) のうち、mk_e5.py で測っていない 8 問 (版 v29、def と 1vhce、1T・4T、種 1〜3)。残りの 48 問は検出の手間だけで道筋が変わらない。"""
import json
A={'def':'0','e':'1vhce'}; J=[]
P=['binkar10_1','dcmulti','h80x6320d','neos-960392','qnet1','rout','cvs16r128-89','neos-1456979']
for s in (1,2,3):
    for t in (1,4):
        for i,p in enumerate(P):
            k=['def','e']; k=k if (s+i)%2 else k[::-1]; J.extend([p,s,300,t,x,{'ENOMOTO_MIP_DWBOUND':A[x]}] for x in k)
json.dump(J,open('jobs_e6.json','w'),indent=0); print(len(J))
