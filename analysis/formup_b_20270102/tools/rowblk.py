"""行の束の最小値の行 (枢の列がない問題用)。LP の双対 π を使い、行の束 R (K = R の列) ごとに g = c - Σ_{R の外} π a を目的にして束だけを整数で解き、g x_K >= 下界 を足す。
束の外の行を落とした緩和の最小値なので、実行可能な整数解を切らない (g は何でもよい)。
python3 rowblk.py 問題 最適 [行の数] [回数] [束の数] [出力]"""
import sys; sys.path.insert(0,'.')
from lib import *
import time
from multiprocessing import Pool
def lpx(m):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',60.); q=dict(m); q['I']=np.zeros(len(m['c']),bool); h.passModel(toh(q)); h.run(); s=h.getSolution(); G['st']=h.modelStatusToString(h.getModelStatus())
    return h.getInfo().objective_function_value,np.array(s.col_value),np.array(s.row_dual)
def grow(seed,A,C,x,w,NR,NC):
    ip,ix=A.indptr,A.indices; R={seed}; K=set(map(int,ix[ip[seed]:ip[seed+1]])); cnt=collections.Counter()
    def touch(js):
        for j in js:
            c=C.indices[C.indptr[j]:C.indptr[j+1]]
            if len(c)<=400:
                for i in c: cnt[int(i)]+=1
    touch(K)
    while len(R)<NR and cnt:
        b=max((i for i in cnt if i not in R),key=lambda i:(cnt[i]/(ip[i+1]-ip[i]))*(1. if w[i] else .5),default=None)
        if b is None: break
        new=set(map(int,ix[ip[b]:ip[b+1]]))-K
        if len(K)+len(new)>NC: cnt[b]=-1e9 if 0 else 0; del cnt[b]; continue
        R.add(b); K|=new; touch(new)
    for i,c in cnt.items():
        if c==ip[i+1]-ip[i]: R.add(i)
    return sorted(R),sorted(K)
def solve(a):
    R,K=a
    if not G['I'][K].any(): return K,np.zeros(len(K)),-1e30,0.,0.   # 整数列がない束は HiGHS の mip_dual_bound が 0 のままになるので使わない (式も出ない)
    out=np.ones(G['A'].shape[0],bool); out[R]=False; AK=G['A'][:,K]; g=G['c'][K]-AK.T@(G['pi']*out); sc=max(1e-9,float((abs(G['c'][K])+abs(AK.T)@abs(G['pi']*out)).max())); g[abs(g)<1e-7*sc]=0   # 目的の桁に比べて誤差の大きさの係数は、解く前に 0 にする (g は何でもよいので正しさは変わらない)
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',3.)
    h.passModel(toh(dict(A=G['A'].tocsr()[R][:,K].tocsc(),c=g,lb=G['lb'][K],ub=G['ub'][K],rl=G['rl'][R],ru=G['ru'][R],I=G['I'][K]))); t=time.time(); h.run()
    ok=h.getModelStatus() in (highspy.HighsModelStatus.kOptimal,highspy.HighsModelStatus.kTimeLimit)
    return K,g,h.getInfo().mip_dual_bound if ok else -1e30,float(g@G['x'][K]),time.time()-t
import os
NCX=int(os.environ.get("NCX","600"))
G={}
def best(p,m):
    import glob,gzip
    d={nm:j for j,nm in enumerate(m['cn'])}; A=m['A']; B=None
    for f in glob.glob(f'../sol/{p}.*.sol.gz'):
        x=np.zeros(len(m['c']))
        for l in gzip.open(f,'rt'):
            t=l.split()
            if len(t)>=2 and t[0] in d: x[d[t[0]]]=float(t[1])
        ax=A@x; v=max((m['rl']-ax).max(),(ax-m['ru']).max()); k=(v>1e-3,float(m['c']@x),v)
        if B is None or k<B[0]: B=(k,x)
    return B
if __name__=='__main__':
    p,opt=sys.argv[1],float(sys.argv[2]); NR,IT,NB=[int(v) for v in (sys.argv[3:6]+['30','3','60'][len(sys.argv[3:6]):])]; m=read(f'../mps/{p}.mps.gz'); XS=best(p,m); print('公開解 目的 %.10g 行の破れ %.1e'%XS[0][1:] if XS else '公開解なし'); LG=[]; WK=0.; BAD=0; v0=None; M0=m['A'].shape[0]; rng=np.random.default_rng(1); NR=min(NR,max(5,M0//4))   # 束が問題全体にならないように
    for it in range(IT+1):
        v,x,pi=lpx(m); v0=v if v0 is None else v0; fr=m['I']&(abs(x-np.round(x))>1e-6); print(f'回 {it} LP {v:.6g} ({G["st"]}) 閉じ {100*(v-v0)/(opt-v0):.1f}% 分数 {fr.sum()} 行 {m["A"].shape[0]}',flush=True)
        LG.append((round(100*(v-v0)/(opt-v0),2) if opt!=v0 else None,G['st']))
        if it==IT or G['st']!='Optimal': break
        A=m['A'].tocsr(); A0=A[:M0]; C=m['A'].tocsc(); G.update(A=m['A'],c=m['c'],lb=m['lb'],ub=m['ub'],rl=m['rl'],ru=m['ru'],I=m['I'],pi=pi,x=x); C0=A0.tocsc()
        act=np.flatnonzero(abs(pi[:M0])>1e-9); act=act if len(act) else np.arange(M0); sd=rng.choice(act,min(NB,len(act)),replace=False); t=time.time()
        bl={tuple(map(tuple,grow(int(s),A0,C0,x,abs(pi)>1e-9,NR,NCX))) for s in sd}; tg=time.time()-t
        with Pool(1) as P: res=P.map(solve,[(list(a),list(b)) for a,b in bl],chunksize=1)
        WK+=sum(r[4] for r in res)+tg
        new=[(K,g,b) for K,g,b,l,_ in res if abs(b)<1e15 and abs(g).max()>0 and b-l>1e-6*max(abs(g).max(),abs(l))]; print(f'   束 {len(bl)} 破れ {len(new)} 育て {tg:.1f} 秒 解き計 {sum(r[4] for r in res):.1f} 秒',flush=True)
        if not new: break
        if XS:
            vi=[(b-float(g@XS[1][K]),b,abs(g).max()) for K,g,b in new]; w=max(vi); BAD+=sum(a>1e-5*max(c_,abs(b_)) for a,b_,c_ in vi); print('   公開解の破れの最大 %.3g (下界 %.6g、係数の最大 %.3g)'%w,flush=True)
        E=sp.lil_matrix((len(new),len(m['c'])))
        for i,(K,g,b) in enumerate(new): E[i,K]=g
        m['A']=sp.vstack([m['A'],E]).tocsc(); m['rl']=np.r_[m['rl'],[b-1e-6*max(abs(g).max(),abs(b)) for _,g,b in new]]; m['ru']=np.r_[m['ru'],[INF]*len(new)]; m['rn']=list(m['rn'])+[f'L{it}_{i}' for i in range(len(new))]
    if len(sys.argv)>6: write(m,sys.argv[6])
    import json; print('JSON',json.dumps(dict(p=p,n=len(m['c']),m=M0,lp0=v0,lp=v,opt=opt,log=LG,work=round(WK,1),added=m['A'].shape[0]-M0,bad=BAD,sol=bool(XS)),default=float))
