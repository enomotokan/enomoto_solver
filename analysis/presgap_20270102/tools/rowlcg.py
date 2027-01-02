"""行の試しの段 1〜3 を、同じ行で比べる: python rowlcg.py <rowprobe2 の実行ファイル> <前処理の後の MPS> [名前] [行の数 K] [段 2 の秒] [段 3 の秒] [段 3 の 1 行の手間 (CP-SAT の deterministic time)]
行 = 「締まれば今の LP 解が切れる側の端」を、LP 解からの近さの順に K 本。段 3 は、整数だけの行を取り出した問題 (元の緩和なので、矛盾は元でも正しい) に「活動 = 端の値」を足して、CP-SAT (LCG の代わり、Apache-2.0、1 スレッド、LP なし) で解く。
鍵: 仮定の文字の一部だけで矛盾すれば (sufficient assumptions)、その節から残りの列を 0 に固定できる (`core`)"""
import sys,os,json,time; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from rowprobe2 import run
from lib import *
from ortools.sat.python import cp_model
def cand(m,x):
    A=m['A'].tocsr(); act=A@x; C=[]; lb,ub=m['lb'],m['ub']
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
        if len(J)<2 or not m['I'][J].all() or np.abs(V-np.round(V)).max()>1e-9 or np.abs(V).max()>1e6: continue
        g=float(np.gcd.reduce(np.abs(np.round(V)).astype(np.int64))); mn=np.where(V>0,V*lb[J],V*ub[J]).sum(); mx=np.where(V>0,V*ub[J],V*lb[J]).sum(); L=max(m['rl'][i],mn); U=min(m['ru'][i],mx)
        if not (abs(L)<1e9 and abs(U)<1e9): continue
        L=g*np.ceil(L/g-1e-6); U=g*np.floor(U/g+1e-6)
        if L>=U: continue
        for up,d in ((0,L+g-act[i]),(1,act[i]-U+g)):
            if d>1e-6: C.append((-min(d/g,1)/len(J)**.5,i,up,L,U,g,abs((L if not up else U)-(mn if not up else mx))<1e-6))
    # 2 つの順を交互に: 近さ ÷ √長さ と、近さ × 仮定で一度に決まる自由な列の数 (端が活動の端と同じ行だけ)
    C.sort(); n=np.diff(A.indptr); fr=lambda i: int((lb[A.indices[A.indptr[i]:A.indptr[i+1]]]<ub[A.indices[A.indptr[i]:A.indptr[i+1]]]).sum())
    F=sorted((c for c in C if c[6]),key=lambda c:c[0]*len_(n,c[1])**.5*fr(c[1])); out=[]; s=set()
    for k in range(len(C)):
        for c in (C[k],F[k] if k<len(F) else None):
            if c is not None and (c[1],c[2]) not in s: s.add((c[1],c[2])); out.append(c)
    return out
def len_(n,i): return float(n[i])
def implint(m):
    """等式で整数に決まる連続列 (係数で割ると、ほかの係数と右辺が全部整数) を整数とみなす。飽きるまで"""
    A=m['A'].tocsr(); I=m['I'].copy(); E=[i for i in np.where(m['rl']==m['ru'])[0] if A.indptr[i+1]-A.indptr[i]<=2000]; ch=True
    while ch:
        ch=False; R=[]
        for i in E:
            J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]; c=np.where(~I[J])[0]
            if len(c)>1: R.append(i)
            elif len(c)==1:
                w=np.r_[V,m['rl'][i]]/V[c[0]]
                if np.abs(w-np.round(w)).max()<1e-9 and np.abs(w).max()<1e7: I[J[c[0]]]=True; ch=True
        E=R
    return I
def sat(m):
    """整数だけの行の CP-SAT の問題"""
    A=m['A'].tocsr(); M=cp_model.CpModel(); X={}; B=np.diff(A.indptr); BIG=1e6
    def var(j):
        if j not in X: l,u=m['lb'][j],m['ub'][j]; X[j]=M.new_bool_var('') if l==0 and u==1 else M.new_int_var(int(np.ceil(max(l,-BIG)-1e-6)),int(np.floor(min(u,BIG)+1e-6)),'')
        return X[j]
    ok=lambda j: m['I'][j] and (abs(m['lb'][j])<=BIG and abs(m['ub'][j])<=BIG); nr=0
    # 連続列 c は k/SC (k は整数) で表し、丸めの差 0.5/SC の分だけ行の両端をゆるめる (緩和なので矛盾は元でも正しい)
    SC=1000; Z={}
    def cont(j):
        if j not in Z: Z[j]=M.new_int_var(int(np.floor(m['lb'][j]*SC)),int(np.ceil(m['ub'][j]*SC)),'')
        return Z[j]
    okc=lambda j: abs(m['lb'][j])<=BIG and abs(m['ub'][j])<=BIG
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
        if not len(J) or not all(ok(j) if m['I'][j] else okc(j) for j in J): continue
        co=~m['I'][J]; s=next((s for s in (1,2,5,10,100,1000,10000) if np.abs(V*s-np.round(V*s)).max()<1e-9*s),None)
        if s is None or np.abs(V).max()*s>1e9: continue
        sc=SC if co.any() else 1; rx=float((np.abs(V[co])*.5/SC).sum())+(1e-6 if co.any() else 0); W=np.round(V*s).astype(np.int64)*np.where(co,1,sc); l,u=m['rl'][i]-rx,m['ru'][i]+rx
        l=int(np.ceil(l*s*sc-1e-6)) if l>-1e9 else cp_model.INT_MIN; u=int(np.floor(u*s*sc+1e-6)) if u<1e9 else cp_model.INT_MAX
        M.add_linear_constraint(cp_model.LinearExpr.weighted_sum([cont(j) if c else var(j) for j,c in zip(J,co)],[int(v) for v in W]),l,u); nr+=1
    return M,X,nr
def s3(m,C,tl,det):
    t0=time.time(); M,X,nr=sat(m); r=dict(rows=nr,tb=round(time.time()-t0,2)); hit=[]; seen=0; un=0; A=m['A'].tocsr(); q=dict(m,cn=None,rn=None,rl=m['rl'].copy(),ru=m['ru'].copy(),ub=m['ub'].copy(),lb=m['lb'].copy()); wk=0.; core=[0,0]; n0=len(M.proto.constraints); first=-1
    for s,i,up,L,U,g,end in C:
        if time.time()-t0>tl: break
        J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
        if not all(j in X for j in J): continue
        L=max(L,q['rl'][i]); U=min(U,q['ru'][i])
        if L>=U: continue
        K=M.clone(); Y=lambda j: K.get_bool_var_from_proto_index(X[j].index) if m['lb'][j]==0 and m['ub'][j]==1 else K.get_int_var_from_proto_index(X[j].index)
        e=cp_model.LinearExpr.weighted_sum([Y(j) for j in J],[int(round(v)) for v in V]); K.add(e==int(U if up else L))
        if seen:
            for (i2,lo,hi) in hit: J2=A.indices[A.indptr[i2]:A.indptr[i2+1]]; V2=A.data[A.indptr[i2]:A.indptr[i2+1]]; K.add_linear_constraint(cp_model.LinearExpr.weighted_sum([Y(j) for j in J2],[int(round(v)) for v in V2]),lo,hi)
        S=cp_model.CpSolver(); p=S.parameters; p.num_workers=1; p.max_deterministic_time=det; p.max_time_in_seconds=max(1.,tl-(time.time()-t0)); p.linearization_level=0; p.cp_model_presolve=True; p.cp_model_probing_level=0; p.symmetry_level=0; st=S.solve(K); seen+=1; wk+=S.response_proto.deterministic_time
        if st==cp_model.INFEASIBLE:
            if up: q['ru'][i]=U-g
            else: q['rl'][i]=L+g
            lo,hi=q['rl'][i],q['ru'][i]; hit.append((i,int(lo) if lo>-1e12 else cp_model.INT_MIN,int(hi) if hi<1e12 else cp_model.INT_MAX)); first=first if first>=0 else round(time.time()-t0,2)
        elif st==cp_model.UNKNOWN: un+=1
    r.update(seen=seen,hit=len(hit),unk=un,det=round(wk,2),first=first,t=round(time.time()-t0,2)); return r,q,[h[0] for h in hit]
if __name__=='__main__':
    ex,p=sys.argv[1:3]; a=sys.argv[3:]+['']*5; nm=a[0] or os.path.basename(p); K,t2,t3,det=int(a[1] or 40),float(a[2] or 40),float(a[3] or 40),float(a[4] or 1); m=read(p); KK=float(os.environ.get('LPT','60')); r=dict(p=nm,size=[*map(int,m['A'].shape),int(m['A'].nnz)]); z=lp(m,tl=KK)
    if z[1]!='Optimal': print(json.dumps(r|dict(err='LP '+z[1]))); sys.exit()
    r['lp']=z[0]; I0=m['I']; C=cand(m,z[2]); r['cand']=len(C); C=C[:K]; L=lambda q:(lambda w:w[0] if w[1]=='Optimal' else w[1])(lp(q,tl=KK))
    s,q=run(m,ex,10,0.01,1,'row',z[2]); r['s1']={k:s.get(k) for k in ('seen1','hit1','t1','bad')}; r['lp1']=L(q) if s.get('hit1') else None
    os.environ['ONLY2']=','.join(f'{c[1]}:{c[2]}' for c in C); s,q=run(m,ex,0,t2,3000,'row',z[2]); r['s2']={k:s.get(k) for k in ('seen2','hit2','first2','t2','bad')}; r['lp2']=L(q) if s.get('hit2') else None
    m3=dict(m,I=implint(m)); _,b=run(m3,ex,0,0,1,'row',z[2]); m3['lb'],m3['ub']=b['lb'],b['ub']; r['implint']=int((m3['I']&~m['I']).sum()); s,q,h=s3(m3,C,t3,det); q['I']=m['I']; r['s3']=s; r['lp3']=L(q) if h else None; na=np.diff(m['A'].tocsr().indptr); r['hit_len']=[int(na[x]) for x in h[:30]]; print(json.dumps(r),flush=True)
