import sys, highspy, numpy as np
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(sys.argv[1]); lp=h.getLp()
n,m=lp.num_col_,lp.num_row_; lo=np.array(lp.col_lower_); up=np.array(lp.col_upper_)
A=lp.a_matrix_; st=np.array(A.start_); ix=np.array(A.index_); v=np.array(A.value_)
rl=np.array(lp.row_lower_); ru=np.array(lp.row_upper_); inf=1e30
isinf=lambda x: abs(x)>=inf
rows=[[] for _ in range(m)]
for j in range(n):
    for k in range(st[j],st[j+1]): rows[ix[k]].append((j,v[k]))
cand=[j for j in range(n) if isinf(lo[j]) or isinf(up[j])]
print("列",n,"行",m,"無限の側がある列",len(cand),"両側",sum(isinf(lo[j]) and isinf(up[j]) for j in cand))
dlo=lo.copy(); dup=up.copy()
for i,row in enumerate(rows):
    tl=[(a*lo[j] if a>0 else a*up[j]) for j,a in row]; tu=[(a*up[j] if a>0 else a*lo[j]) for j,a in row]
    ninl=[k for k,t in enumerate(tl) if isinf(t)]; ninu=[k for k,t in enumerate(tu) if isinf(t)]
    smn=sum(t for t in tl if not isinf(t)); smx=sum(t for t in tu if not isinf(t))
    for k,(j,a) in enumerate(row):
        rmn = smn-(0 if isinf(tl[k]) else tl[k]) if (not ninl or ninl==[k]) else None
        rmx = smx-(0 if isinf(tu[k]) else tu[k]) if (not ninu or ninu==[k]) else None
        if not isinf(ru[i]) and rmn is not None:
            w=(ru[i]-rmn)/a
            if a>0: dup[j]=min(dup[j],w)
            else: dlo[j]=max(dlo[j],w)
        if not isinf(rl[i]) and rmx is not None:
            w=(rl[i]-rmx)/a
            if a>0: dlo[j]=max(dlo[j],w)
            else: dup[j]=min(dup[j],w)
fixed=[j for j in cand if (isinf(lo[j]) and not isinf(dlo[j])) or (isinf(up[j]) and not isinf(dup[j]))]
still=[j for j in cand if (isinf(lo[j]) and isinf(dlo[j])) or (isinf(up[j]) and isinf(dup[j]))]
print("導いた境界で無限の側が有限になる列",len(fixed),"ならない",len(still))
for j in still[:3]:
    print(" 例",lp.col_names_[j] if lp.col_names_ else j,"境界",lo[j],up[j],"行数",st[j+1]-st[j],"係数",[(ix[k],v[k],rl[ix[k]],ru[ix[k]],len(rows[ix[k]])) for k in range(st[j],st[j+1])][:4])
