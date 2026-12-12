# 元の模型で x=1 を置き、行の活動の範囲による境界の伝播 (連続の列も含む) で矛盾が出るかを見る
import highspy, numpy as np, json, sys, random
p=sys.argv[1]; S=int(sys.argv[2]); only_int=len(sys.argv)>3
h=highspy.Highs(); h.setOptionValue('output_flag',False); h.readModel(__import__('os').environ.get('MPS',f'.miplib_cache/{p}.mps'))
if 'PRE' in __import__('os').environ: h.setOptionValue('presolve_rule_off',int(__import__('os').environ['PRE'])); h.presolve(); lp=h.getPresolvedLp()
else: lp=h.getLp()
print('n',lp.num_col_,'m',lp.num_row_,'nnz',len(lp.a_matrix_.value_))
A=lp.a_matrix_; n=lp.num_col_; m=lp.num_row_
lo0=np.array(lp.col_lower_,float); up0=np.array(lp.col_upper_,float); isint=np.array([int(t) for t in lp.integrality_])>0
L=np.array(lp.row_lower_); U=np.array(lp.row_upper_); INF=1e20
lo0[lo0<=-INF]=-np.inf; up0[up0>=INF]=np.inf; L[L<=-INF]=-np.inf; U[U>=INF]=np.inf
st=np.array(A.start_); cols=np.repeat(np.arange(n),np.diff(st)); rows=np.array(A.index_); a=np.array(A.value_,float)
names=list(lp.col_names_); idx={s:i for i,s in enumerate(names)}
R=json.load(open(f'/tmp/claude-0/-home-user-enomoto-solver/0940cac6-7976-5f69-8985-f03edf76dce8/scratchpad/hpc/{p}_rem.json'))
TR=True
def prop(lo,up,it=200):
    for k in range(it):
        cmin=np.where(a>0,a*lo[cols],a*up[cols]); cmax=np.where(a>0,a*up[cols],a*lo[cols])
        imn=~np.isfinite(cmin); imx=~np.isfinite(cmax)
        smin=np.bincount(rows,np.where(imn,0,cmin),m); smax=np.bincount(rows,np.where(imx,0,cmax),m)
        nmn=np.bincount(rows,imn,m); nmx=np.bincount(rows,imx,m)
        if np.any((nmn==0)&(smin>U+1e-6)) or np.any((nmx==0)&(smax<L-1e-6)): return None
        # 列 j の残りの活動: smin - cmin_j (その列が有限のとき)
        rmin=np.where(imn, np.where(nmn[rows]==1, smin[rows], -np.inf), np.where(nmn[rows]==0, smin[rows]-cmin, -np.inf))
        rmax=np.where(imx, np.where(nmx[rows]==1, smax[rows], np.inf), np.where(nmx[rows]==0, smax[rows]-cmax, np.inf))
        with np.errstate(invalid='ignore',divide='ignore'):
            # a x <= U - rmin ; a x >= L - rmax
            ub_from_U=np.where(a>0,(U[rows]-rmin)/a,np.inf); lb_from_U=np.where(a<0,(U[rows]-rmin)/a,-np.inf)
            lb_from_L=np.where(a>0,(L[rows]-rmax)/a,-np.inf); ub_from_L=np.where(a<0,(L[rows]-rmax)/a,np.inf)
        nub=np.minimum(ub_from_U,ub_from_L); nlb=np.maximum(lb_from_U,lb_from_L)
        nub=np.nan_to_num(nub,nan=np.inf); nlb=np.nan_to_num(nlb,nan=-np.inf)
        newup=up.copy(); np.minimum.at(newup,cols,nub); newlo=lo.copy(); np.maximum.at(newlo,cols,nlb)
        newup[isint]=np.floor(newup[isint]+1e-6); newlo[isint]=np.ceil(newlo[isint]-1e-6)
        if only_int: newup[~isint]=up[~isint]; newlo[~isint]=lo[~isint]
        if np.any(newlo>newup+1e-6): return None
        ch=np.sum((newup<up-1e-6))+np.sum(newlo>lo+1e-6)
        # 連続の締めは小さすぎる変化を無視
        lo,up=newlo,newup
        if TR: print("  it",k,"changes",ch,"fixed ints",int(np.sum(isint&(lo==up))))
        if ch==0: break
    return lo,up
base=prop(lo0.copy(),up0.copy()); lo,up=base; TR=False
print('root prop: fixed ints',int(np.sum(isint&(lo==up))))
cand=[s for s in R['all'] if s not in set(R['base']) and s in idx]; random.seed(1); smp=random.sample(cand,S)
inf=0
for s in smp:
    j=idx[s]; l2=lo.copy(); u2=up.copy(); 
    if lo[j]==up[j]: continue
    l2[j]=1
    r=prop(l2,u2); inf+= r is None
print('cand',len(cand),'already fixed by root prop',sum(1 for c in cand if lo[idx[c]]==up[idx[c]]));print('probing-fixed sample',S,'x=1 infeasible by propagation',inf)
