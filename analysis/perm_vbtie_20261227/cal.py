import glob,re,statistics as st
R=[]
for f in sorted(glob.glob('/tmp/one/cal.*.err')):
    v=[]
    for l in open(f):
        if l.startswith('VBTIE-DIAG') and 't_all' in l:
            g=lambda k: float(re.search(r'\b%s (\S+)'%k,l)[1])
            v.append((g('act'),g('chg'),g('touched'),g('t_ord'),g('t_fix'),g('work')))
    if not v: continue
    s=[sum(x[i] for x in v) for i in range(6)]
    R.append(s); print('%-22s act %.2e chg %.2e t_fix/act %.1fns  t_fix/chg %.0fns t_ord/touch %.1fns  work/act %.1f t_fix %.4f'%(f[13:-4],s[0],s[1],1e9*s[4]/max(1,s[0]),1e9*s[4]/max(1,s[1]),1e9*s[3]/max(s[2],1),s[5]/max(1,s[0]),s[4]/len(v)))
# 相対誤差の 2 乗を最小にする重み (格子)
best=min(((sum((__import__('math').log((a*s[0]+c*s[1])/(1e9*s[4])))**2 for s in R if s[0]>1000),a,c) for a in range(0,80,2) for c in range(0,1200,20) if a+c>0))
print(best)
from math import log
b=min((max(abs(log((a*s[0]+c*s[1]+w*s[5])/(1e9*s[4]))) for s in R if s[0]>2e5) + sum(log((a*s[0]+c*s[1]+w*s[5])/(1e9*s[4]))**2 for s in R)/len(R),a,c,w) for a in range(2,20,2) for c in range(0,200,20) for w in (0,.3,.5,.8,1,1.3,1.6,2,2.5,3))
print('3つ',b)
_,a,c,w=b
print(sorted((round((a*s[0]+c*s[1]+w*s[5])/(1e9*s[4]),2)) for s in R))
