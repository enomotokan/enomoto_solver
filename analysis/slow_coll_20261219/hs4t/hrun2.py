import sys, highspy
h=highspy.Highs(); h.setOptionValue("threads",int(sys.argv[2])); h.setOptionValue("time_limit",600.0)
h.setOptionValue("log_file",sys.argv[3])
for kv in sys.argv[4:]:
    k,v=kv.split('='); h.setOptionValue(k, {'true':True,'false':False}.get(v, int(v) if v.lstrip('-').isdigit() else (float(v) if v.replace('.','',1).isdigit() else v)))
h.readModel(sys.argv[1]); h.run()
