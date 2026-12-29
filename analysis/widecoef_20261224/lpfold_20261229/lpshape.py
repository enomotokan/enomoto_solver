"""LP の前処理の札 (ENOMOTO_T_SCALE_POW2・ENOMOTO_T_LPCHECK_FIXED) の切と入で、前処理の後の大きさ・答え・秒を比べる: python3 lpshape.py 出力 並列 回数 mps..."""
import sys,os,subprocess,json,time,re
from concurrent.futures import ThreadPoolExecutor
P='''import sys,time
from enomoto_solver import Model
m=Model(); m.readModel(sys.argv[1])
for v in m.variables: v.vtype=float
t=time.perf_counter(); s=m.solve(threads=1,time_limit=float(sys.argv[2])); print("R",s.status,repr(s.objective),time.perf_counter()-t)'''
def run(a):
    f,v=a; e=dict(os.environ,ENOMOTO_T_SCALE_POW2=v,ENOMOTO_T_LPCHECK_FIXED=v)
    o=subprocess.run([sys.executable,'-c',P,f,'120'],env=e,capture_output=True,text=True).stdout
    r=[l for l in o.splitlines() if l.startswith('R ')]; p=[re.sub(r' \(.*','',l) for l in o.splitlines() if l.startswith('Presolve')]
    return os.path.basename(f),v,r[-1].split()[1:] if r else ['落ちた','nan','0'],p[-1:] 
if __name__=='__main__':
    out,w,n=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]); jobs=[(f,v) for f in sys.argv[4:] for k in range(n) for v in(('0','1') if k%2==0 else('1','0'))]
    with ThreadPoolExecutor(w) as ex, open(out,'w') as h:
        for r in ex.map(run,jobs): h.write(json.dumps(r,ensure_ascii=False)+'\n'); h.flush()
