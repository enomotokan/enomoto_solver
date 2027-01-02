exec(open('t1.py').read().split("N,T,two,cl=nodes(m)")[0])
import sys
def flow(m):
    N,T,two,cl=nodes(m); A=m['A'].tocsr(); n=A.shape[1]
    adj=collections.defaultdict(set)
    for c in cl:
        for a in c: adj[a].update(c)
    good=set(); E=[]
    for S in N:
        L=sorted(S); col={}; ok=True; comps=[]
        for r in L:
            if r in col: continue
            col[r]=0; st=[r]; cc=[r]
            while st and ok:
                a=st.pop()
                for b in L:
                    if b!=a and b not in adj[a]:
                        if b not in col: col[b]=1-col[a]; st.append(b); cc.append(b)
                        elif col[b]==col[a]: ok=False; break
            comps.append(cc)
        if ok:
            good.add(S)
            for cc in comps: E.append(([x for x in cc if col[x]==0],[x for x in cc if col[x]==1]))
    keep=np.ones(A.shape[0],bool)
    for i in range(A.shape[0]):
        s,e=A.indptr[i:i+2]; v=A.data[s:e]
        if m['ru'][i] in (0,2) and m['rl'][i]==-INF and frozenset(A.indices[s:e][v!=0]) in good: keep[i]=False
    r=[];c=[];v=[]; cr=[]; k=0
    for a,b in E:
        r+= [k]*(len(a)+len(b)); c+=a+b; v+=[1.]*len(a)+[-1.]*len(b); k+=1
    M=sp.csr_matrix((v,(r,c)),shape=(k,n)); k2=len(E)
    # 片側 <= 1 (Σ<=2 の代わり)
    P=sp.csr_matrix((np.ones(sum(len(a) for a,_ in E)),([i for i,(a,_) in enumerate(E) for _ in a],[x for a,_ in E for x in a])),shape=(k2,n))
    q=dict(m); q['A']=sp.vstack([A[keep],M,P]).tocsc(); q['rl']=np.r_[m['rl'][keep],np.zeros(k),np.full(k2,-INF)]; q['ru']=np.r_[m['ru'][keep],np.zeros(k),np.ones(k2)]
    q['rn']=[x for x,w in zip(m['rn'],keep) if w]+[f'F{i}' for i in range(k)]+[f'P{i}' for i in range(k2)]
    print('点',len(N),'等式に',len(good),'式',k,stat(q),flush=True); return q
if __name__=='__main__':
    t=time.time(); q=flow(m); pickle.dump(q,open('turama_f.pkl','wb')); print(time.time()-t)
    h=hpre(q,threads=1); print('HiGHS の後',stat(h),time.time()-t,flush=True); pickle.dump(h,open('turama_fh.pkl','wb')); print('LP',lp(h)[:2],time.time()-t,flush=True); kinds(h,14,6)
