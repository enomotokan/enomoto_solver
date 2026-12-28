"""P58 で split_real_fractions が右辺・境界をずらす問題を数える (元の mps のまま、同じ式)"""
import highspy,math,sys,os
D='/home/user/enomoto_solver/.miplib_cache/'; E=2.0**-52
def near(v):
    if not math.isfinite(v) or abs(v)>=1e30: return False
    k=round(v); d=abs(v-k); s=1e-9*(1+abs(k)); return any(abs(d-t)<=32*E*(1+abs(k)) for t in (s,2*s))
n=0
for p in sys.argv[1:]:
    h=highspy.Highs(); h.silent(); 
    if h.readModel(D+p+'.mps')!=highspy.HighsStatus.kOk: print('読めない',p); continue
    l=h.getLp(); it=[str(t).endswith('kInteger') for t in l.integrality_] or [False]*l.num_col_; n+=1
    c=sum(near(a)+near(b) for a,b,i in zip(l.col_lower_,l.col_upper_,it) if not i); A=l.a_matrix_; r=0
    lo,up=l.row_lower_,l.row_upper_; st,ix,va=list(A.start_),list(A.index_),list(A.value_)
    for j in range(l.num_col_):
        if it[j]: continue
        for k in range(st[j],st[j+1]): r+=near(lo[ix[k]]/va[k])+near(up[ix[k]]/va[k])
    if c or r: print('ずれる',p,c,r,flush=True)
print('読めた',n)
