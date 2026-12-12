# 規則を 1 つずつ切った HiGHS の前処理の後の LP 緩和の値 (根の LP の値) と、消えた整数列の数
import highspy, sys, time
p=sys.argv[1]
for off in [int(x) for x in sys.argv[2].split(',')]:
    t=time.time(); h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1)
    if off: h.setOptionValue('presolve_rule_off',off)
    h.readModel(f'.miplib_cache/{p}.mps'); lp=h.getLp(); h.presolve(); q=h.getPresolvedLp(); tp=time.time()-t
    keep=set(q.col_names_); ri=sum(1 for n,it in zip(lp.col_names_,lp.integrality_) if int(it) and n not in keep)
    q.integrality_=[highspy.HighsVarType.kContinuous]*q.num_col_
    g=highspy.Highs(); g.setOptionValue('output_flag',False); g.setOptionValue('threads',1); g.setOptionValue('presolve','off'); g.passModel(q); g.run()
    print(p,'off',off,'rows',q.num_row_,'cols',q.num_col_,'nnz',len(q.a_matrix_.value_),'removed int',ri,'root LP',g.getInfo().objective_function_value,'presolve s',round(tp,1),'total s',round(time.time()-t,1),flush=True)
