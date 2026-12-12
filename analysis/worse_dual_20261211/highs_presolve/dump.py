import highspy, sys, json
p=sys.argv[1]
def rem(off):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1)
    if off: h.setOptionValue('presolve_rule_off',off)
    h.readModel(f'.miplib_cache/{p}.mps'); lp=h.getLp(); h.presolve(); k=set(h.getPresolvedLp().col_names_)
    return [n for n,t in zip(lp.col_names_,lp.integrality_) if int(t) and n not in k]
a=set(rem(0)); b=set(rem(98304))
json.dump({'all':sorted(a),'base':sorted(b)},open(f'/tmp/claude-0/-home-user-enomoto-solver/0940cac6-7976-5f69-8985-f03edf76dce8/scratchpad/hpc/{p}_rem.json','w'))
print(len(a),len(b),len(a-b),len(b-a))
