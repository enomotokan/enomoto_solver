from d4 import *; import sys
m=pickle.load(open('doon_h.pkl','rb')); lo,up,drop,cl=merge(m); A=m['A'].tocsr(); n=A.shape[1]; keep=~drop
def run(nm,fix=None):
    R=[];C=[];V=[];rl=[];ru=[];k=0
    for z in sorted(lo):
        a,b=lo[z],up[z]; L,U=m['lb'][z],m['ub'][z]
        if nm=='sum':
            for x,v in a.items():
                if v>L: R.append(k);C.append(x);V.append(-(v-L))
            R.append(k);C.append(z);V.append(1.);rl.append(L);ru.append(INF);k+=1
            for x,v in b.items():
                if v<U: R.append(k);C.append(x);V.append(U-v)
            R.append(k);C.append(z);V.append(1.);rl.append(-INF);ru.append(U);k+=1
        if nm=='fm':   # z を消した 1 行 (Σ(a-L)y + Σ(U-b)x <= U-L)
            for x,v in a.items():
                if v>L: R.append(k);C.append(x);V.append(v-L)
            for x,v in b.items():
                if v<U: R.append(k);C.append(x);V.append(U-v)
            rl.append(-INF);ru.append(U-L);k+=1
    M=sp.csr_matrix((V,(R,C)),shape=(k,n)); q=dict(m); q['A']=sp.vstack([A[keep],M]).tocsc(); q['rl']=np.r_[m['rl'][keep],rl]; q['ru']=np.r_[m['ru'][keep],ru]; q['rn']=[x for x,w in zip(m['rn'],keep) if w]+[f'T{i}' for i in range(k)]
    print(nm,stat(q),'LP',lp(q)[:2],flush=True); h=hpre(q); print('  HiGHS の前処理の後',stat(h),'LP',lp(h)[:2],flush=True); pickle.dump((q,h),open(f'doon_{nm}.pkl','wb')); return h
run(sys.argv[1])
