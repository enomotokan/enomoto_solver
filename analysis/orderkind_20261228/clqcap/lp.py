import highspy,sys,glob
for f in sys.argv[1:]:
    h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("threads",1); h.readModel(f); m=h.getLp()
    h.setOptionValue("solve_relaxation",True); h.run()
    print(f,m.num_row_,m.num_col_,h.getNumNz(),h.modelStatusToString(h.getModelStatus()),round(h.getInfo().objective_function_value,4),flush=True)
