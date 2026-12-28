import sys,glob,os,subprocess,re,json
from concurrent.futures import ThreadPoolExecutor
C='''
import sys, enomoto_solver as e
M=e.Model(); M.readModel(sys.argv[1]); s=M.solve(threads=1,time_limit=300,lp_solver="ipm_crossover"); print("RESULT",s.status,repr(s.objective))
'''
H='''
import sys,highspy
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(sys.argv[1]); h.run(); print("RESULT",h.modelStatusToString(h.getModelStatus()).lower(),h.getObjectiveValue())
'''
T={"ENOMOTO_XO_PUSH_TRIAL":"1"}; F=dict(T,ENOMOTO_T_XO_MEGIDDO_TIME_FACTOR="1e-9")
A={"off":{},"trial":T,"f0":dict(F,ENOMOTO_T_XO_PUSH_TRIAL_BASE="0"),"f0c1000":dict(F,ENOMOTO_T_XO_PUSH_TRIAL_BASE="0",ENOMOTO_T_XO_PUSH_TRIAL_CAP="1000"),"f1e6c100":dict(F,ENOMOTO_T_XO_PUSH_TRIAL_BASE="1e6",ENOMOTO_T_XO_PUSH_TRIAL_CAP="100"),"f1e6":dict(F,ENOMOTO_T_XO_PUSH_TRIAL_BASE="1e6"),"f1e7":dict(F,ENOMOTO_T_XO_PUSH_TRIAL_BASE="1e7")}
norm=lambda l:re.sub(r"\b(t|total|ftran|btran|rows|update|refactor|time)=[0-9.]+s?|[0-9.]+ ?(ms|s)\b","T",l)
def run(c,f,e): q=subprocess.run([sys.executable,"-c",c,f],env=dict(os.environ,ENOMOTO_DEBUG_CROSSOVER="1",ENOMOTO_DEBUG_IPM="1",**e),capture_output=True,text=True,errors="replace"); return q.stdout[q.stdout.rfind("RESULT"):].split(),[norm(l) for l in q.stderr.split("\n") if l.startswith("CROSSOVER")]
def one(f):
    o={a:run(C,f,e) for a,e in A.items()}; h=run(H,f,{})[0]; n=os.path.basename(f)
    ok=lambda r:r[0][1:2]==h[1:2] and abs(float(r[0][2])-float(h[2]))<=1e-6*(1+abs(float(h[2])))
    fir={a:[re.search(r": (\w+) \(used",l)[1] for l in o[a][1] if "left after" in l] for a in A}
    drop=lambda L:[l for l in L if "push trial" not in l and "megiddo work" not in l]
    return n,{a:ok(o[a]) for a in A},fir,drop(o["off"][1])==drop(o["trial"][1]),{a:o[a][0][1:] for a in A if not ok(o[a])},h
with ThreadPoolExecutor(4) as ex: R=list(ex.map(one,sorted(glob.glob(sys.argv[1]+"/*"))))
for a in A: print(a,"一致",sum(r[1][a] for r in R),"/",len(R),"試し",sum(bool(r[2][a]) for r in R),"勝ち",sum("Optimal" in r[2][a] for r in R))
print("off と trial の道筋が同じ",sum(r[3] for r in R)); [print(r[0],r[4],r[5]) for r in R if r[4]]; print("違う",[r[0] for r in R if not r[3]])
