"""置き換えの形 R (prod.replace) が元と同じ問題かを小さい乱数の問題で照合する: python3 fuzzR.py 件数 種。
0-1 の (x, z) の点ごとに、w の費用を乱数 (正も負も) にした最小値を元と R で比べる。行の外し過ぎ (緩み) も足し過ぎ (切り) も、値の違いか実行可能性の違いで出る。"""
import sys; sys.path.insert(0,'.')
from lib import *
import random
from prod import detect,replace
N=int(sys.argv[1]); random.seed(int(sys.argv[2])); hit=bad=0
def val(m):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); [h.setOptionValue(o,1e-9) for o in ('primal_feasibility_tolerance','dual_feasibility_tolerance','mip_feasibility_tolerance')]; h.setOptionValue('mip_rel_gap',0.); h.setOptionValue('mip_abs_gap',0.); h.passModel(toh(m)); h.run(); return h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value
for it in range(N):
    nx=random.randint(1,3); g=random.randint(2,4); nb=nx+g; n=nb+nx*g; R=[({nx+k:1. for k in range(g)},1.,1.)]; W=lambda i,k:nb+i*g+k
    for i in range(nx):
        for k in range(g):
            w=W(i,k); R+=[({w:1.,i:-1.,nx+k:-1.},-1.,INF),({w:1.,i:-1.},-INF,0.),({w:1.,nx+k:-1.},-INF,0.)]
    for _ in range(random.randint(0,2)): R.append(({j:float(random.choice([-2,-1,1,2])) for j in random.sample(range(nb),random.randint(1,nb))},-INF,float(random.randint(-1,3))))
    E=sp.lil_matrix((len(R),n))
    for i,(d,_,_) in enumerate(R):
        for a,b in d.items(): E[i,a]=b
    cont=random.random()<.3; I=np.ones(n,bool); I[nb:]=False
    if cont: I[:nx]=False
    m=dict(A=E.tocsc(),c=np.array([float(random.randint(-5,5)) for _ in range(n)]),lb=np.zeros(n),ub=np.ones(n),rl=np.array([r[1] for r in R]),ru=np.array([r[2] for r in R]),I=I,cn=[f'c{j}' for j in range(n)],rn=[f'r{i}' for i in range(len(R))])
    gb,a,b=detect(m); q,k=replace(m,gb,b)
    if q is None: continue
    hit+=1
    for _ in range(3):
        c=np.array([float(random.randint(-5,5)) for _ in range(n)]); u,v=val(dict(m,c=c)),val(dict(q,c=c))
        if u[0]!=v[0] or (u[0]=='Optimal' and abs(u[1]-v[1])>1e-6): bad+=1; print('違い',it,u,v); break
print('件数',N,'置き換えた',hit,'違い',bad)
