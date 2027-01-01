from lib import *; import pickle,time
exec(open('d3.py').read().split("m=pickle")[0].split('import *;')[1].replace(' import pickle,time','import pickle,time'))
def project(m,mode):
    """連続に扱える整数列 z が「0-1 1 本との大 M」だけに現れ、上側・下側の 0-1 がつり合いの行 (Σin=Σout) の両側か同じクリークに入るとき、z を消す。
    mode 'sum': 1 本ずつの和 (z ≥ Σ a x、z ≤ Σ b x) にして z を残す。'thr': しきい値の行 (厳密な射影) で z を消す"""
    lo,up,drop,cl=merge(m); A=m['A'].tocsr(); C=m['A'].tocsc(); rows=[]; drp=drop.copy(); kill=[]
    for z in sorted(set(lo)|set(up)):
        zr=C.indices[C.indptr[z]:C.indptr[z+1]]
        if not drop[zr].all(): print('残',m['cn'][z]); continue
        a=lo.get(z,{}); b=up.get(z,{})
        cnt=collections.Counter(i for x in list(a)+list(b) for i in C.indices[C.indptr[x]:C.indptr[x+1]] if not drop[i])
        i=max(cnt,key=lambda i:(cnt[i],-A[i].nnz)); j=A.indices[A.indptr[i]:A.indptr[i+1]]; v=A.data[A.indptr[i]:A.indptr[i+1]]
        assert m['rl'][i]==m['ru'][i]==0 and (abs(v)==1).all(), (m['cn'][z],cnt.most_common(3))
        P=set(j[v>0]); N=set(j[v<0]); 
        if sum(x in P for x in a)<sum(x in N for x in a): P,N=N,P
        bad=[x for x in a if x not in P]+[x for x in b if x not in N]
        L,U=m['lb'][z],m['ub'][z]
        la={x:max(L,a.get(x,L)) for x in P}; ub={x:min(U,b.get(x,U)) for x in N}
        if bad: rows.append(('bad',z,len(bad)))
        # しきい値
        last=None; n=0
        for th in sorted(set(la.values())):
            Y=frozenset(x for x in P if la[x]>=th); X=frozenset(x for x in N if ub[x]>=th)
            if len(X)==len(N): continue
            if last and last[1]==X: continue   # 同じ X なら大きい Y (小さい th) が支配
            last=(Y,X); rows.append((Y,X)); n+=1
        kill.append((z,n,len(bad)))
    return rows,drp,kill,cl
if __name__=='__main__':
    m=pickle.load(open('doon_h.pkl','rb')); rows,drp,kill,cl=project(m,'thr')
    print('しきい値の行',sum(n for _,n,_ in kill),collections.Counter((n,b) for _,n,b in kill))
    R=[r for r in rows if r[0]!='bad']; n=m['A'].shape[1]
    M=sp.lil_matrix((len(R),n))
    for k,(Y,X) in enumerate(R):
        for x in Y: M[k,x]=1
        for x in X: M[k,x]=-1
    keep=~drp; q=dict(m); q['A']=sp.vstack([m['A'].tocsr()[keep],M.tocsr()]).tocsc(); q['rl']=np.r_[m['rl'][keep],np.full(len(R),-INF)]; q['ru']=np.r_[m['ru'][keep],np.zeros(len(R))]; q['rn']=[x for x,k in zip(m['rn'],keep) if k]+[f'T{k}' for k in range(len(R))]
    print('射影の後',stat(q)); t=time.time(); print('LP',lp(q)[:2],time.time()-t)
    h=hpre(q); print('HiGHS の前処理の後',stat(h)); print('LP',lp(h)[:2]); pickle.dump((q,h),open('doon_t.pkl','wb')); kinds(h)
