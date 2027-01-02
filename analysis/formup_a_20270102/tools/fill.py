"""緩和の解 (.sol: 名前 値) を元の問題に埋める: python3 fill.py 元 解。(i) 残した整数列を固定 (ii) 残した連続列のうち「ほかの連続列の式 (等式) で決まらない」ものも固定 (iii) 残した列を全部固定"""
from lib import *; import sys,time
m=read(sys.argv[1]); N={n:j for j,n in enumerate(m['cn'])}; v={}
for l in open(sys.argv[2]):
    t=l.split()
    if len(t)>=2 and t[0] in N: v[N[t[0]]]=float(t[1])
A=m['A'].tocsr(); dep=set()     # 等式に係数 -1/+1 で 1 本だけ孤立した形で決まる列、または等式に現れない連続列
ineq=set(j for j in v if not m['I'][j]); 
for i in range(A.shape[0]):
    if m['rl'][i]==m['ru'][i]:
        J=A.indices[A.indptr[i]:A.indptr[i+1]]
        if not m['I'][J].any():
            for j in J: ineq.discard(j)
C=m['A'].tocsc(); core=[]
for j in v:
    if m['I'][j]: continue
    if j in ineq: continue
    e=sum(m['rl'][i]==m['ru'][i] for i in C.indices[C.indptr[j]:C.indptr[j+1]])
    if e>1: core.append(j)
print('緩和の解の列',len(v),'芯の連続列',len(core))
for nm,F in (('整数だけ',[j for j in v if m['I'][j]]),('芯だけ',core),('整数+芯',core+[j for j in v if m['I'][j]]),('全部',list(v))):
    lb=m['lb'].copy();ub=m['ub'].copy()
    for j in F: x=round(v[j]) if m['I'][j] else v[j]; lb[j]=ub[j]=min(max(x,m['lb'][j]),m['ub'][j])
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',20.); h.passModel(toh(dict(m,lb=lb,ub=ub))); t=time.time(); h.run(); print(nm,len(F),h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value,round(time.time()-t,2),flush=True)
