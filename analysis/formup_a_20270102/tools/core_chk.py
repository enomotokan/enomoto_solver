"""芯の緩和の照合 (README 8.2 の (i)〜(iii)): 小さい乱数の MIP で、芯の下界・埋め直し・実行不能の扱いを HiGHS の答えと比べる: python3 core_chk.py 件数 種"""
from lib import *; from core_drop import drop; import sys
def run(z):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('mip_rel_gap',0.); h.passModel(toh(z)); h.run(); return h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value,np.array(h.getSolution().col_value)
R=np.random.default_rng(int(sys.argv[2])); ct=collections.Counter()
for it in range(int(sys.argv[1])):
    n,mm=int(R.integers(4,10)),int(R.integers(2,8)); I=R.random(n)<.75; c=R.integers(-5,6,n).astype(float); z=I&(R.random(n)<.45); c[z]=0
    A=R.integers(-4,5,(mm,n))*(R.random((mm,n))<.45); ub=np.where(R.random(n)<.7,1.,3.); x0=np.round(R.random(n)*ub); b=A@x0+R.integers(-1,3,mm); eq=R.random(mm)<.2
    m=dict(A=sp.csc_matrix(A.astype(float)),c=c,off=0.,lb=np.zeros(n),ub=ub,I=I,rl=np.where(eq,b,-INF).astype(float),ru=b.astype(float),sense=highspy.ObjSense.kMinimize,cn=[f'x{i}' for i in range(n)],rn=[f'r{i}' for i in range(mm)])
    q,S,hit=drop(m)
    if not S.any() or hit.all() or not q['I'].any() or not hit.any(): ct['対象外']+=1; continue
    a=run(m); g=run(q); ct['見た']+=1
    if g[0]=='Infeasible': ct['芯が実行不能']+=1; assert a[0]=='Infeasible',it; continue
    assert g[0]=='Optimal',(it,g[0])
    if a[0]=='Optimal': assert g[1]<=a[1]+1e-5,(it,g[1],a[1])
    k=np.where(~S)[0]; y=dict(m,lb=m['lb'].copy(),ub=m['ub'].copy())
    for v,j in zip(g[2],k):
        if I[j]: y['lb'][j]=y['ub'][j]=round(v)
    f=run(y)
    if f[0]=='Optimal':
        assert a[0]=='Optimal' and f[1]>=a[1]-1e-5,it
        if f[1]<=g[1]+1e-5: ct['最適と言った']+=1; assert abs(f[1]-a[1])<3e-5,it
        else: ct['埋まったが値が高い']+=1
    else: ct['埋まらない']+=1; ct['埋まらないが元は解ける']+=a[0]=='Optimal'
print(dict(ct),'違い 0')
