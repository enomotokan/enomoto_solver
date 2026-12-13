import highspy, numpy as np, math
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel("/home/user/enomoto_solver/.miplib_cache/assign1-5-8.mps")
lp=h.getLp(); n=lp.num_col_; m=lp.num_row_
it=list(lp.integrality_)
for j in range(n): h.changeColIntegrality(j, highspy.HighsVarType.kContinuous)
h.run(); x=np.array(h.getSolution().col_value); print("LP", h.getInfo().objective_function_value)
A=lp.a_matrix_; start=A.start_; idx=A.index_; val=A.value_
rows=[[] for _ in range(m)]
for j in range(n):
    for k in range(start[j],start[j+1]): rows[idx[k]].append((j,val[k]))
lo=lp.row_lower_; up=lp.row_upper_; cu=lp.col_upper_
best=[]
nfrac=sum(1 for j in range(n) if it[j]!=highspy.HighsVarType.kContinuous and abs(x[j]-round(x[j]))>1e-6)
print("fractional ints", nfrac)
for i in range(m):
    if not math.isfinite(lo[i]) or math.isfinite(up[i]): continue
    # row: sum c_j x_j >= lo  ->  -sum c_j x_j <= -lo
    terms=[(j,-c) for j,c in rows[i]]; rhs=-lo[i]
    ints=[(j,a) for j,a in terms if it[j]!=highspy.HighsVarType.kContinuous]
    conts=[(j,a) for j,a in terms if it[j]==highspy.HighsVarType.kContinuous]
    # continuous at lb 0: s = sum of negative-coef continuous contributions (a<0 -> -a*x >= 0)
    s=sum(-a*x[j] for j,a in conts if a<0)
    bv=0
    for d in sorted(set(abs(a) for j,a in ints)):
        for comp in (False,True):
            # complement ints with x>0.5 if comp
            b=rhs/d; t=[]
            for j,a in ints:
                if comp and x[j]>0.5: b-=a/d; t.append((j,-a/d,1-x[j]))
                else: t.append((j,a/d,x[j]))
            f=b-math.floor(b)
            if f<1e-3 or f>1-1e-3: continue
            lhs=sum((math.floor(aa)+max(0,(aa-math.floor(aa))-f)/(1-f))*v for j,aa,v in t)
            viol=lhs - s/(d*(1-f)) - math.floor(b)
            bv=max(bv,viol)
    best.append((bv,i))
best.sort(reverse=True); print("rows with violated cMIR:", sum(1 for v,i in best if v>1e-4), "top", best[:5])
