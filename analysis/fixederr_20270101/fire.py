# SHIFT_EXACT が働く問題を数え、札の切・入で答えと時間を比べる: fire.py 版の置き場 秒 ファイル...
import subprocess,sys,os,re,time
from concurrent.futures import ThreadPoolExecutor as T
V,tl,*fs=sys.argv[1:]
C='import sys,enomoto_solver as e\nM=e.Model();M.readModel(sys.argv[1]);s=M.solve(threads=1,time_limit=float(sys.argv[2]),log=False,**({"node_limit":1} if sys.argv[3]=="mip" else {}))\nprint("R",s.status,repr(s.objective))'
def one(a):
    f,v=a; e={**os.environ,"PYTHONPATH":V,"ENOMOTO_DEBUG_SHIFT_EXACT":"1","ENOMOTO_T_SHIFT_EXACT":v}; t=time.time()
    o=subprocess.run([sys.executable,"-c",C,f,tl,"mip" if "/p58/" in f else "lp"],env=e,capture_output=True,text=True,stdin=subprocess.DEVNULL); o=o.stdout+o.stderr
    r=re.findall(r"^R (.*)$",o,re.M); g=[abs(float(x)) for x in re.findall(r"^SHIFT_EXACT: .*off by (\S+)\)",o,re.M)]
    return r[-1] if r else o[-200:],len(g),max(g,default=0),time.time()-t
A=[(f,v) for f in fs for v in "01"]
with T(4) as t: R=dict(zip(A,t.map(one,A)))
n=0
for f in fs:
    a,b=R[f,"0"],R[f,"1"]
    if b[1] or a[0]!=b[0]: n+=1; print(os.path.basename(f),"| 切",a[0],"%.1f 秒"%a[3],"| 入",b[0],"%.1f 秒"%b[3],"| 行",b[1],"最大のずれ %.1e"%b[2])
print("問題",len(fs),"働いた・違う",n)
