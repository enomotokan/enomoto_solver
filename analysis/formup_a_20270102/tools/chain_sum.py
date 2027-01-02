"""鎖の足し合わせ + 切り詰め (在庫の言葉なし)。等式の行を、符号が逆で 2 行に出る連続列でつなぐ。つながりが 1 本の線になる所で、区間 [k, l] の行の和を作る:
 (a) 全切り詰め: 和 Σ a z >= D の中で、可変上限 z <= u x を持つ列を全部置き換え、係数を min(u a, D) に切る (手 k を行の和に当てた形)
 (b) 選び切り詰め: 列ごとに z のままか置き換えかを、LP の点で小さい方に選ぶ (行を足した後の流れの被覆の形)
 (c) (b) に加え、置き換える列の上限を、その列が流せる先の残り D_t (列の出る行から右の和、逆向きの列もあれば両側) に切る ((l,S) の形)
点を切る式がなくなるまで LP に足す: python3 chain_sum.py 問題.mps.gz 形(a|b|c) 秒"""
from lib import *; import sys,time
m=read(sys.argv[1]); mode=sys.argv[2]; TL=float(sys.argv[3]); A=m['A'].tocsr(); C=m['A'].tocsc(); I=m['I']; eq=m['rl']==m['ru']; lb,ub=m['lb'],m['ub']; n=A.shape[1]
vub={}
for i in range(A.shape[0]):
    s,e=A.indptr[i:i+2]
    if e-s==2:
        for sg,r in ((1,m['ru'][i]),(-1,-m['rl'][i])):
            if r==0:
                P=[(j,sg*v) for j,v in zip(A.indices[s:e],A.data[s:e])]; p=[q for q in P if q[1]>0]; z=[q for q in P if q[1]<0]
                if len(p)==1 and len(z)==1 and not I[p[0][0]] and I[z[0][0]] and lb[p[0][0]]==0 and lb[z[0][0]]==0: u=-z[0][1]/p[0][1]; j=p[0][0]; vub[j]=min(vub.get(j,(INF,0)),(u,z[0][0]))
E0=[i for i in np.where(eq)[0] if not I[A.indices[A.indptr[i]:A.indptr[i+1]]].any()]; ES=set(E0); nb=collections.defaultdict(set)
for j in range(n):
    if I[j]: continue
    R=[(i,v) for i,v in zip(C.indices[C.indptr[j]:C.indptr[j+1]],C.data[C.indptr[j]:C.indptr[j+1]]) if i in ES]
    if len(R)==2 and R[0][1]==-R[1][1]: nb[R[0][0]].add(R[1][0]); nb[R[1][0]].add(R[0][0])
seen=set(); lines=[]
for i in E0:
    if i in seen or len(nb[i])!=1: continue
    L=[i]; seen.add(i)
    while True:
        x=[k for k in nb[L[-1]] if k not in seen]
        if len(nb[L[-1]])>2: L=[]; break
        if not x: break
        L.append(x[0]); seen.add(x[0])
    if len(L)>2: lines.append(L)
print('可変上限の列',len(vub),'線',[len(L) for L in lines])
def sumrow(L,k,l): r=A[L[k:l+1]].sum(0); r=np.asarray(r).ravel(); J=np.where(abs(r)>1e-9)[0]; return J,r[J],float(m['rl'][L[k:l+1]].sum())
T0=time.time(); SR=[]
for L in lines:
    at={};
    for t,i in enumerate(L):
        for j in A.indices[A.indptr[i]:A.indptr[i+1]]: at.setdefault(j,[]).append(t)
    d=m['rl'][L]
    for k in range(len(L)):
        for l in range(k,len(L)):
            for sg in (1,-1):
                D=sg*float(d[k:l+1].sum())
                if D>1e-9: SR.append((L,k,l,sg,D,at,d))
print('区間の和',len(SR)); B={}; OP=np.load(sys.argv[4]) if len(sys.argv)>4 else None; worst=0.
def base(a):
    L,k,l,sg,D,at,d=SR[a]
    if a not in B:
        J,v,_=sumrow(L,k,l); v=sg*v; ok=all(lb[j]==0 for j in J); P=[(j,c) for j,c in zip(J,v) if c>0]; z=[]
        for j,c in P:
            if j in vub: u,x=vub[j]; t=at[j][0]; F=D if mode!='c' else min(D,max(sg*float(d[t:l+1].sum()),0.)); z.append((j,c,x,min(u*c,F)))
            else: z.append((j,c,None,0.))
        B[a]=z if ok else None
    return B[a]
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); q=dict(m,I=np.zeros(n,bool)); h.passModel(toh(q)); h.run(); print('LP',h.getInfo().objective_function_value,flush=True); na=0; rd=0; have=set()
while time.time()-T0<TL:
    x=np.array(h.getSolution().col_value); V=[]
    for a in range(len(SR)):
        b=base(a)
        if b is None: continue
        D=SR[a][4]; s=0.; ch=[]
        for j,c,y,f in b:
            if y is None: s+=c*x[j]; ch.append((j,c))
            elif mode=='a' or f*x[y]<c*x[j]: s+=f*x[y]; ch.append((y,f))
            else: s+=c*x[j]; ch.append((j,c))
            if s>=D*(1-1e-6): break
        else: V.append(((D-s)/D,a,ch))
    V.sort(key=lambda t:-t[0]); V=V[:2000]
    if not V: print('切る式なし'); break
    for _,a,ch in V:
        w=collections.defaultdict(float); [w.__setitem__(j,w[j]+c) for j,c in ch]; worst=max(worst,(SR[a][4]-sum(c*OP[j] for j,c in w.items()))/SR[a][4]) if OP is not None else 0.; h.addRow(SR[a][4],INF,len(w),np.array(list(w),dtype=np.int32),np.array(list(w.values()),dtype=float)); na+=1
    h.run(); rd+=1; print('周',rd,'足した',na,'LP',h.getInfo().objective_function_value,round(time.time()-T0,1),flush=True)
print('終わり LP',h.getInfo().objective_function_value,'最適解の一番大きい破れ (右辺との比)',worst)
