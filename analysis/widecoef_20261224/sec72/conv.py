import highspy,math
D='/tmp/claude-0/s/690987479085/scratchpad/wtn/tests/data/lp_bugs/'
for s in (27022,29720,25837,11518):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.readModel(f'in{s}.mps'); m=h.getLp(); a=m.a_matrix_
    f=lambda v:repr(float(v)) if math.isfinite(v) else ('inf' if v>0 else '-inf')
    rows=[[] for _ in range(m.num_row_)]
    if 'Colwise' in str(a.format_):
        for j in range(m.num_col_):
            for k in range(a.start_[j],a.start_[j+1]): rows[a.index_[k]].append((j,a.value_[k]))
    else:
        for i in range(m.num_row_):
            for k in range(a.start_[i],a.start_[i+1]): rows[i].append((a.index_[k],a.value_[k]))
    L=[f'{m.num_col_} {m.num_row_}']+[f'{f(l)} {f(u)} {f(c)}'+(' i' if 'Int' in str(t) else '') for l,u,c,t in zip(m.col_lower_,m.col_upper_,m.col_cost_,m.integrality_)]
    L+=[f'{f(l)} {f(u)} {len(r)} '+' '.join(f'{j} {f(v)}' for j,v in r) for l,u,r in zip(m.row_lower_,m.row_upper_,rows)]
    open(D+f'bigm_mip_{s}.txt','w').write('\n'.join(L)+'\n'); h.run(); print(s,m.offset_,m.num_col_,m.num_row_,h.getInfo().objective_function_value)
