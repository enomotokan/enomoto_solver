import highspy,numpy as np,sys,scipy.sparse as sp
D=__import__('os').environ['CLS_DIR']+'/'; sd=int(sys.argv[1])
h=highspy.Highs(); h.silent(); h.readModel(D+'irish0.mps'); lp=h.getLp(); n,m=lp.num_col_,lp.num_row_
A=lp.a_matrix_; M=sp.csc_matrix((np.array(A.value_),np.array(A.index_),np.array(A.start_)),shape=(m,n))
g=np.random.default_rng(sd); p=g.permutation(n); q=g.permutation(m); M=M[:,p][q,:].tocsc(); M.sort_indices()
l=highspy.HighsLp(); l.num_col_,l.num_row_=n,m; l.col_cost_=np.zeros(n); l.col_lower_=np.array(lp.col_lower_)[p]; l.col_upper_=np.array(lp.col_upper_)[p]
l.row_lower_=np.array(lp.row_lower_)[q]; l.row_upper_=np.array(lp.row_upper_)[q]
l.a_matrix_.format_=highspy.MatrixFormat.kColwise; l.a_matrix_.start_=M.indptr; l.a_matrix_.index_=M.indices; l.a_matrix_.value_=M.data
for ce in ("on","off"):
    k=highspy.Highs(); k.silent(); k.passModel(l)
    for a,b in dict(presolve="off",solver="ipx",ipm_iteration_limit=200,run_crossover="off",run_centring=ce=="on",threads=1).items(): k.setOptionValue(a,b)
    k.run(); x=np.empty(n); x[p]=np.array(k.getSolution().col_value); np.savetxt(D+f'hp{sd}_{ce}.txt',x,fmt='%.17g')
