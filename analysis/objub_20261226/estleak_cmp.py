"""`ENOMOTO_MIP_DEBUG_ESTLEAK=1` の空回しあり (名前.1.log) となし (名前.0.log) の 1T のログの道筋を、時計で変わる所と空回し自身の出力を除いて突き合わせる。引数はログの置き場"""
import re,sys,glob,os
d=sys.argv[1]
N=r'\d+(?:\.\d+)?(?:e[+-]?\d+)?'
def norm(l):
    l=re.sub(r'Some\([^)]*\)','S',l); l=re.sub(r'hist \[.*','',l)
    l=re.sub(r'expected Some\([^)]*\)s','E',l)
    l=re.sub(r'(secs?|outer|solve|front_secs|time|at|wall|cpu|rss)("?[:= ]+)'+N,r'\1 T',l)
    l=re.sub(N+r'\s*(s\b|ms\b|us\b|MB|GB|sec|%)','T',l)
    return l
skip=lambda l: re.search(r'nodes +\d+ open|TRSTAT|EARLYHEUR|front_secs|ticks_per|/s\b',l) is not None
same=0;tot=0
for f in sorted(glob.glob(d+'/*.0.log')):
    A=[norm(l) for l in open(f,errors='replace') if not skip(l)]; B=[]; m=None
    g=f.replace('.0.log','.1.log')
    if not os.path.exists(g): continue
    for l in open(g,errors='replace'):
        if skip(l): continue
        if 'ESTLEAK' in l: m=len(B); continue
        B.append(norm(l))
    if m is None: continue
    k=next((i for i,(x,y) in enumerate(zip(A,B)) if x!=y),min(len(A),len(B)))
    if k<m:
        A2,B2=A[k:],B[m:]
    else: A2,B2=A[k:],B[k:]
    j=next((i for i,(x,y) in enumerate(zip(A2,B2)) if x!=y),None)
    n=os.path.basename(f)[:-6]; tot+=1
    ok=j is None and len(A2)==len(B2); same+=ok
    print(n,len(A),'k',k,'m',m,'同じ' if ok else f'違い {j}')
    if j is not None: print('   -',A2[j].strip()[:200]);print('   +',B2[j].strip()[:200])
print(same,'/',tot)
