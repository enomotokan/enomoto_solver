# 解のない 2 問 (neos859080・stein45inf) の見抜きの遅さ (HEAD5 の依頼 2026-12-28): 既定の形、1T・4T × (種 1〜3、並べ替え q1・q2 の種 1)、120 秒・直列
import json, subprocess, sys
from pathlib import Path
A=Path(__file__).resolve().parents[1]; C=A.parent/'.miplib_cache'; J=[]
for p in ('neos859080','stein45inf'):
    for q in (1,2):
        d=C/f'{p}_q{q}.mps'
        if not d.exists(): subprocess.run([sys.executable,'-I',str(A/'frac_20261226/permute_mps.py'),str(C/f'{p}.mps'),str(d),str(q)],check=True)
    J+=[[n,s,120,f'inf2_{t}T',{'THREADS':str(t)}] for t in (1,4) for n,s in ((p,1),(p,2),(p,3),(p+'_q1',1),(p+'_q2',1))]
json.dump(J,open('jobs.json','w')); print(len(J))
