# 解の行の破れを有理数で: python3 viol.py 問題 スレッド 回数
import sys,re,subprocess
from fractions import Fraction as F
L=[l.split() for l in open(sys.argv[1])]; n,m=map(int,L[0]); R=L[1+n:1+n+m]
for _ in range(int(sys.argv[3])):
    try: o=subprocess.run([sys.executable,sys.path[0]+'/k9.py',sys.argv[1],sys.argv[2],'0'],capture_output=True,text=True,timeout=12).stdout
    except subprocess.TimeoutExpired: print('返らない'); continue
    r=[l for l in o.splitlines() if re.match(r'R [a-z]',l)][-1]; x=[F(float(v)) for v in r[r.index('[')+1:-1].split(',')]; w=0;rel=0
    for q in R:
        a=[(int(q[3+2*k]),F(float(q[4+2*k]))) for k in range(int(q[2]))]; t=sum(v*x[j] for j,v in a); s=sum(abs(v*x[j]) for j,v in a); lo,up=float(q[0]),float(q[1])
        v=max(F(lo)-t if lo>-1e300 else 0, t-F(up) if up<1e300 else 0); 
        if v>w: w=v; rel=float(v)/float(s)
    print(r.split()[2],'破れ',float(w),'行の大きさとの比',f'{rel:.1e}')
