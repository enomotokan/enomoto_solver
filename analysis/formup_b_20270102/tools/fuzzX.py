"""写しの形 (fam.addext) の同値を最適値で照合する: python3 fuzzX.py 件数 種 [neg]。費用を 3 通りに替え、まとめた後の問題と写しの形を HiGHS で解いて最適値を比べる。
neg は写しの下限・上限の行 (最後の組のもの) の係数を壊さず、y = Σ y_k の右辺を 1 ずらした負の対照。LP の値は写しの形が元以上のはずなので、それも見る。"""
import sys; sys.path.insert(0,'.')
from lib import *
import random,fam,fuzzF
N=int(sys.argv[1]); random.seed(int(sys.argv[2])); neg='neg' in sys.argv; rng=np.random.default_rng(int(sys.argv[2])); hit=bad=cmp_=lpb=up=0
def mip(m):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('mip_rel_gap',0.); h.setOptionValue('mip_abs_gap',1e-9); h.setOptionValue('mip_feasibility_tolerance',1e-9); h.setOptionValue('primal_feasibility_tolerance',1e-9); h.passModel(toh(m)); h.run()
    s=h.getModelStatus(); return h.getInfo().objective_function_value if s==highspy.HighsModelStatus.kOptimal else 'inf' if s in (highspy.HighsModelStatus.kInfeasible,highspy.HighsModelStatus.kUnboundedOrInfeasible) else str(s)
for it in range(N):
    m,*_=fuzzF.gen(); m['ub']=np.minimum(m['ub'],9.); m['lb']=np.maximum(m['lb'],-4.); q,rep=fam.merge(m); X=[]; G,F,c,K,drop=fam.detect(q,ext=X,force=True)
    if not X: continue
    hit+=1; M,b=fam.mat(F,len(rep)); z=fam.addext(fam.rep(q,M,b,drop) if F else fam.rep(q,sp.csr_matrix((0,len(rep))),np.zeros(0),drop),X)
    if neg: z['rl']=z['rl'].copy(); z['ru']=z['ru'].copy(); z['rl'][-2:]+=1; z['ru'][-2:]+=1
    for _ in range(3):
        c=rng.integers(-5,6,len(rep)).astype(float); q['c']=c; z['c']=np.r_[c,np.zeros(len(z['lb'])-len(rep))]; a,d=mip(q),mip(z); cmp_+=1
        if a!=d and (isinstance(a,str) or isinstance(d,str) or abs(a-d)>1e-5): bad+=1; (bad<4 and not neg) and print('違い',it,a,d)
        if not isinstance(a,str) and not neg: u,v=lp(q)[0],lp(z)[0]; lpb+=v<u-1e-6; up+=v>u+1e-6
print('件数',N,'写しが出た',hit,'比べた最適値',cmp_,'違い',bad,'| LP が下がった',lpb,'上がった',up)
