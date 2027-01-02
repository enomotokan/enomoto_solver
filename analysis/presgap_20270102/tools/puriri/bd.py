import sys; sys.path.insert(0,'/home/user/enomoto_solver/analysis/presgap_20270102/tools')
from lib import *
S=sys.argv[1]; m=read(S+'/inst/neos-3216931-puriri.mps.gz'); N={c:i for i,c in enumerate(m['cn'])}
H=highspy.Highs(); H.setOptionValue("output_flag",False); H.setOptionValue("threads",1); H.passModel(toh(m)); H.presolve(); h=froml(H.getPresolvedLp()); z=lp(h); s=highspy.HighsSolution(); s.col_value=list(z[2]); s.row_value=list(h['A']@z[2]); s.value_valid=True; H.postsolve(s); X=np.array(H.getSolution().col_value)
P=np.array([N[c] for c in h['cn']]); sh=np.round(X[P]-z[2]); lo,up=m['lb'].copy(),m['ub'].copy(); lo[P]=np.maximum(lo[P],h['lb']+sh); up[P]=np.minimum(up[P],h['ub']+sh)
T=[j for j in P if (lo[j],up[j])!=(m['lb'][j],m['ub'][j])]; Z=set(P.tolist()); gone=[j for j in range(len(lo)) if j not in Z]
q=dict(m,lb=lo,ub=up); print('49 本の境界だけ',lp(q)[:2])
g=[j for j in gone if m['I'][j]]; fx0=[j for j in g if abs(X[j])<1e-9]; fx1=[j for j in g if abs(X[j]-1)<1e-9]; print('消えた列',len(gone),'うち整数',len(g),'0',len(fx0),'1',len(fx1))
o=read(S+'/work/puriri_o2.mps'); print('当方',o['A'].shape, '列の順が同じか: 目的の一致',(o['c']==m['c']).mean(),o['cn'][:3],o['cn'][-3:])
for j in T: print(m['cn'][j],'元',(m['lb'][j],m['ub'][j]),'HiGHS',(lo[j],up[j]),'当方',(o['lb'][j],o['ub'][j]),'行',[m['rn'][i] for i in m['A'].indices[m['A'].indptr[j]:m['A'].indptr[j+1]]][:4])
