import numpy as np, scipy.sparse as sp, highspy, re, collections
INF=highspy.kHighsInf
def read(f):
    h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("threads",1); h.readModel(f); l=h.getLp()
    A=sp.csc_matrix((np.array(l.a_matrix_.value_),np.array(l.a_matrix_.index_),np.array(l.a_matrix_.start_)),shape=(l.num_row_,l.num_col_))
    if l.a_matrix_.format_!=highspy.MatrixFormat.kColwise: raise 1
    I=np.array([int(x)==1 for x in l.integrality_]) if len(l.integrality_) else np.zeros(l.num_col_,bool)
    return dict(A=A,c=np.array(l.col_cost_),lb=np.array(l.col_lower_),ub=np.array(l.col_upper_),rl=np.array(l.row_lower_),ru=np.array(l.row_upper_),I=I,cn=list(l.col_names_),rn=list(l.row_names_),off=l.offset_,sense=l.sense_)
def stat(m): A=m['A'];return A.shape, A.nnz, 'bin',int((m['I']&(m['lb']==0)&(m['ub']==1)).sum()),'int',int((m['I']&~((m['lb']==0)&(m['ub']==1))).sum()),'cont',int((~m['I']).sum())
def toh(m):
    l=highspy.HighsLp(); A=m['A'].tocsc(); A.sort_indices(); l.num_row_,l.num_col_=A.shape
    l.col_cost_=m['c'];l.col_lower_=m['lb'];l.col_upper_=m['ub'];l.row_lower_=m['rl'];l.row_upper_=m['ru'];l.offset_=m.get('off',0.);l.sense_=m.get('sense',highspy.ObjSense.kMinimize)
    l.a_matrix_.format_=highspy.MatrixFormat.kColwise; l.a_matrix_.start_=A.indptr.astype(np.int32); l.a_matrix_.index_=A.indices.astype(np.int32); l.a_matrix_.value_=A.data.astype(float)
    l.integrality_=[highspy.HighsVarType.kInteger if x else highspy.HighsVarType.kContinuous for x in m['I']]
    if m.get('cn'): l.col_names_=m['cn']
    if m.get('rn'): l.row_names_=m['rn']
    return l
def froml(l):
    A=l.a_matrix_; S=sp.csc_matrix if A.format_==highspy.MatrixFormat.kColwise else sp.csr_matrix
    M=S((np.array(A.value_),np.array(A.index_),np.array(A.start_)),shape=(l.num_row_,l.num_col_)).tocsc()
    I=np.array([int(x)==1 or int(x)==4 for x in l.integrality_]) if len(l.integrality_) else np.zeros(l.num_col_,bool)
    return dict(A=M,c=np.array(l.col_cost_),lb=np.array(l.col_lower_),ub=np.array(l.col_upper_),rl=np.array(l.row_lower_),ru=np.array(l.row_upper_),I=I,cn=list(l.col_names_),rn=list(l.row_names_),off=l.offset_,sense=l.sense_)
def hpre(m,offrules=0,**o):
    h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("threads",1)
    if offrules: h.setOptionValue("presolve_rule_off",offrules)
    for k,v in o.items(): h.setOptionValue(k,v)
    h.passModel(toh(m)); h.presolve(); r=froml(h.getPresolvedLp()); return r
def lp(m,solver='choose',tl=600,pre='on'):
    h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("threads",1); h.setOptionValue("solver",solver); h.setOptionValue("time_limit",float(tl)); h.setOptionValue("presolve",pre)
    q=dict(m); q['I']=np.zeros(len(m['c']),bool); h.passModel(toh(q)); h.run(); s=h.getSolution()
    return h.getInfo().objective_function_value, h.modelStatusToString(h.getModelStatus()), np.array(s.col_value), np.array(s.col_dual), np.array(s.row_dual)
def write(m,f): h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("threads",1); h.passModel(toh(m)); h.writeModel(f)
def kinds(m,top=22,show=6):
    A=m['A'].tocsr(); I=m['I']; B=I&(m['lb']>=0)&(m['ub']<=1); K=collections.defaultdict(list)
    b=lambda n: n if n<=3 else '4-9' if n<10 else '10+'
    for i in range(A.shape[0]):
        s,e=A.indptr[i:i+2]; j=A.indices[s:e]; v=A.data[s:e]
        ct=collections.Counter((('B' if B[q] else 'I' if I[q] else 'C'),str(int(x)) if abs(x)==1 else ('+' if x>0 else '-')) for q,x in zip(j,v))
        se='=' if m['rl'][i]==m['ru'][i] else '<=' if m['rl'][i]==-INF else '>=' if m['ru'][i]==INF else 'R'
        rh=m['ru'][i] if se!='>=' else m['rl'][i]; K[' '.join(f"{k[0]}{k[1]}:{b(c)}" for k,c in sorted(ct.items()))+' '+se+' '+(f"{rh:g}" if abs(rh)<=2 else 'big')].append(i)
    for k,v in sorted(K.items(),key=lambda x:-len(x[1]))[:top]:
        i=v[0]; s,e=A.indptr[i:i+2]; print(len(v),k,'|',' '.join(f"{x:+g}{m['cn'][j]}" for j,x in list(zip(A.indices[s:e],A.data[s:e]))[:show]),m['rl'][i],m['ru'][i])
    return K
