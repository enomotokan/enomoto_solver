"""wcmp.py の結果の突き合わせ。使い方: wsum.py HiGHS 前の版 候補"""
import sys,json
H,A,B=[dict(json.loads(l) for l in open(f)) for f in sys.argv[1:4]]
from collections import Counter
def cls(s,r):
    st,o,v=r[:3]; h=[x if isinstance(x,(int,float)) else x[0] for x in H[s] if x is not None]
    if st=="infeasible": return "誤答"
    if st!="optimal": return st
    if not h: return "正答?" if v is not None else "境目"
    z=min(h); tol=1e-6*max(1,abs(z))
    if v is None: return "正答" if abs(o-z)<=tol else ("境目" if abs(o-z)<=10*tol else "誤答(許容外)")
    return "正答" if o<=z+tol else "誤答"
c=Counter(); ch=[]
for s in sorted(A):
    a,b=cls(s,A[s]),cls(s,B[s]); c[a,b]+=1
    if a!=b: ch.append((s,a,b,A[s][1],B[s][1],H[s]))
print("前 → 候補:",{f"{a}→{b}":n for (a,b),n in sorted(c.items())})
for x in ch: print(*x)

def tl(r):
    """返した点が許容の内か: 絶対 1e-6 / ソルバーの受け取りの水準 1e-6 + 1e-9 |右辺| (整数性・境界は 1e-6)"""
    if len(r)<4 or r[3] is None: return "点なし"
    b,w,n,q=r[3]
    return "内" if max(b,w,n)<=1.0000001e-6 else ("右辺の相対なら内" if max(b,n)<=1.0000001e-6 and q<=1.0000001 else "外")
for n,D in (("前",A),("候補",B)): print("返した点の許容",n,dict(Counter(tl(D[s]) for s in A)))
for s in sorted(A):
    a,b=tl(A[s]),tl(B[s])
    if a!=b: print("許容が変わった",s,a,"→",b,A[s][3:],B[s][3:])
print("外の種 (候補)",[(s,*("%.1e"%z for z in B[s][3])) for s in sorted(A) if tl(B[s])=="外"][:60])
