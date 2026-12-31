"""HiGHS の前処理の規則を 1 つずつ止めて根の LP を見る: PYTHONPATH=<highspy> python3 rule.py <問題> <規則の番号 (HConst.h の PresolveRuleType)、-1 = 止めない>..."""
import highspy,sys,numpy as np,os
p=sys.argv[1]; f=str(__import__('pathlib').Path(__file__).resolve().parents[3]/'.miplib_cache'/f'{p}.mps')
def run(off,**o):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('presolve_rule_off',off)
    for a,b in o.items(): h.setOptionValue(a,b)
    h.readModel(f); h.presolve(); k=highspy.Highs(); k.setOptionValue('output_flag',False); k.passModel(h.getPresolvedLp()); n=k.getNumCol(); k.changeColsIntegrality(n,np.arange(n,dtype=np.int32),np.zeros(n,dtype=np.uint8)); k.run(); return k.getNumRow(),n,k.getObjectiveValue()
for b in map(int,sys.argv[2:]): print(b,run(0 if b<0 else 1<<b),flush=True)
