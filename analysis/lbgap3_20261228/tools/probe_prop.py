import highspy, sys, math
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.readModel(sys.argv[1]); lp=h.getLp()
A=lp.a_matrix_; m,n=lp.num_row_,lp.num_col_
R=[[] for _ in range(m)]; C=[[] for _ in range(n)]
for j in range(n):
    for k in range(A.start_[j],A.start_[j+1]): R[A.index_[k]].append((j,A.value_[k])); C[j].append(A.index_[k])
L0,U0=list(lp.col_lower_),list(lp.col_upper_); rl,ru=list(lp.row_lower_),list(lp.row_upper_)
B=[j for j in range(n) if lp.integrality_[j]==highspy.HighsVarType.kInteger]
def prop(L,U,maxit=50):
    q=set(range(m)); it=0
    while q and it<maxit*m:
        i=q.pop(); it+=1; es=R[i]
        mn=sum(a*(L[j] if a>0 else U[j]) for j,a in es); mx=sum(a*(U[j] if a>0 else L[j]) for j,a in es)
        if mn>ru[i]+1e-6 or mx<rl[i]-1e-6: return False
        for j,a in es:
            lo=a*(L[j] if a>0 else U[j]); hi=a*(U[j] if a>0 else L[j])
            nl,nu=L[j],U[j]
            if ru[i]<1e30 and math.isfinite(mn):
                b=(ru[i]-(mn-lo))/a
                if a>0: nu=min(nu,b)
                else: nl=max(nl,b)
            if rl[i]>-1e30 and math.isfinite(mx):
                b=(rl[i]-(mx-hi))/a
                if a>0: nl=max(nl,b)
                else: nu=min(nu,b)
            if j in Bs: nl,nu=math.ceil(nl-1e-6),math.floor(nu+1e-6)
            if nl>L[j]+1e-7 or nu<U[j]-1e-7:
                if nl>nu+1e-6: return False
                L[j],U[j]=max(L[j],nl),min(U[j],nu); q.update(C[j])
    return True
Bs=set(B); res={}
for b in B:
    out=[]
    for v in (0,1):
        L,U=L0[:],U0[:]; L[b]=U[b]=v; ok=prop(L,U)
        out.append((ok,{k:(L[k],U[k]) for k in B if k!=b and L[k]==U[k]} if ok else None))
    res[b]=out
eq=0
for b,(o0,o1) in res.items():
    if not(o0[0] and o1[0]): print('fixable', lp.col_names_[b], o0[0], o1[0]); continue
    for k in set(o0[1])&set(o1[1]):
        if o0[1][k]!=o1[1][k]: eq+=1; print('equiv', lp.col_names_[b], lp.col_names_[k], o0[1][k][0], o1[1][k][0]); break
print('equivalences', eq)
