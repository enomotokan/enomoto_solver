import highspy
S=__file__.rsplit('/',1)[0]+'/'
for s in ('198','1190','1789'):
  for pre in ('on','off'):
    for sc in (0,2,4):
      h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('presolve',pre); h.setOptionValue('simplex_scale_strategy',sc); h.readModel(S+f's{s}.mps'); h.run(); i=h.getInfo()
      print(s,'presolve',pre,'scale',sc,h.modelStatusToString(h.getModelStatus()),i.simplex_iteration_count,'%.8g'%i.objective_function_value,'viol %.1e'%i.max_primal_infeasibility)
