# kql3h の得の側の 4T (HEAD5 の依頼 2026-12-28): 既定 / kql3h、直列・交互。版は timok (mkjobs_kl.py) と同じ build (4bf6d70420 + cancel_fix.patch)
# jobs_kg4.json: 4 問 × 種 1〜3 (24 本)。jobs_kg4q.json: 同じ 4 問の行・列の並べ替え q1・q2 (frac_20261226/permute_mps.py) × 種 1 (16 本)
# 並べ替えた mps は .miplib_cache/<問題>_q1.mps に作る (コミットしない)
import json, subprocess, sys
from pathlib import Path
A=Path(__file__).resolve().parents[1]; C=A.parent/'.miplib_cache'
P=(('neos-4359986-taipa',300),('supportcase20',300),('neos-4413714-turia',300),('neos-4532248-waihi',900))
V=[('def',{}),('kql3h',{'ENOMOTO_MIP_OBJUB':'kql3h'})]
def J(p,s,t,i): return [[p,s,t,f'g{a}_4T',dict(e,THREADS='4')] for a,e in (V if i%2==0 else V[::-1])]
a=[j for s in (1,2,3) for i,(p,t) in enumerate(P) for j in J(p,s,t,s+i)]
b=[]
for q in (1,2):
    for i,(p,t) in enumerate(P):
        d=C/f'{p}_q{q}.mps'
        if not d.exists(): subprocess.run([sys.executable,'-I',str(A/'frac_20261226/permute_mps.py'),str(C/f'{p}.mps'),str(d),str(q)],check=True)
        b+=J(f'{p}_q{q}',1,t,q+i)
json.dump(a,open('jobs_kg4.json','w')); json.dump(b,open('jobs_kg4q.json','w')); print(len(a),len(b))
