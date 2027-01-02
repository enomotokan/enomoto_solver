import sys; sys.path.insert(0,'.')
from lib import *
p='neos-3024952-loue'; m=read(f'../mps/{p}.mps.gz'); A=m['A'].tocsr(); c=m['c']
cb=[c[42*b] for b in range(15)]; w=[-A[315,42*b] for b in range(15)]; cap=[m['ru'][21*b] for b in range(15)]
print('費用',cb,'大きさ',w,'上限',cap); D=[143,95,71,57,48]
def blk(D,T=1,integ=True,L=None,cost=None):
    h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("time_limit",25.); h.setOptionValue("mip_rel_gap",0.)
    V=[[h.addVariable(0,highspy.kHighsInf,cb[b],type=highspy.HighsVarType.kInteger if integ else highspy.HighsVarType.kContinuous) for b in range(15)] for g in D]
    for g,d in enumerate(D): h.addConstr(sum(w[b]*V[g][b] for b in range(15))>=d)
    for b in range(15): h.addConstr(sum(V[g][b] for g in range(len(D)))<=cap[b])
    h.run(); return h.getInfo().objective_function_value, h.getInfo().mip_dual_bound
for it in (False,True): r=blk(D,integ=it); print('1 期', '整数' if it else 'LP', r, '×21 =', r[0]*21, r[1]*21)
