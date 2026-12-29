"""MIPLIB の .sol.gz を元の列の順の .x にする (ENOMOTO_MIP_START_FILE 用)。整数列は丸める。HiGHS で読んで行の違反も見る"""
import sys, gzip, numpy as np, highspy, os
for p in sys.argv[1:]:
    f=f"/home/user/p20/sol/{p}.sol.gz"
    if not os.path.exists(f): print(p,"なし"); continue
    h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(f"/home/user/p20/mps/{p}.mps.gz"); lp=h.getLp()
    ix={n:i for i,n in enumerate(lp.col_names_)}; x=np.zeros(lp.num_col_); miss=0
    for l in gzip.open(f,"rt"):
        w=l.split()
        if len(w)<2 or w[0].startswith(("=","#")): continue
        if w[0] in ix: x[ix[w[0]]]=float(w[1])
        else: miss+=1
    I=np.array([t!=highspy.HighsVarType.kContinuous for t in lp.integrality_]) if len(lp.integrality_) else np.zeros(lp.num_col_,bool)
    x[I]=np.round(x[I])
    import scipy.sparse as sp
    a=lp.a_matrix_; A=(sp.csc_matrix if a.format_==highspy.MatrixFormat.kColwise else sp.csr_matrix)((np.array(a.value_),np.array(a.index_),np.array(a.start_)),shape=(lp.num_row_,lp.num_col_))
    r=A@x; v=max(np.max(np.array(lp.row_lower_)-r,initial=0),np.max(r-np.array(lp.row_upper_),initial=0))
    open(f"/home/user/p20/sol/{p}.x","w").write("\n".join(map(repr,x.tolist())))
    print(p,"n",lp.num_col_,"m",lp.num_row_,"int",int(I.sum()),"nz",A.nnz,"obj",float(np.dot(lp.col_cost_,x)+lp.offset_),"viol",v,"miss",miss,"sense",lp.sense_)
