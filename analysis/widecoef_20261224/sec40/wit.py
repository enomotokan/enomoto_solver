"""表に載っていない桁落ちを探す: 当方の答えの点 (前処理なしで解いた点) を ENOMOTO_DEBUG_PRESOLVE_WITNESS_ALL に渡して解き、行の破れが表の誤差 (と点そのものの破れ) を越えるものを出す。wit.py 始め 終わり 版"""
import sys,os,subprocess,re,json
from concurrent.futures import ThreadPoolExecutor
X=dict(a.split("=") for a in sys.argv[4:]); S="/tmp/claude-0/s/690987479085/scratchpad"; A,B,V=int(sys.argv[1]),int(sys.argv[2]),sys.argv[3]
C='''
import sys,os,json
sys.path.insert(0,"/home/user/enomoto_solver/scripts")
import lp_fuzz_wide as W
p=W.gen(int(sys.argv[1]),True); r=W.ours(p)
x=r[2]
if x is not None and len(sys.argv)>2:
    src=open("/home/user/enomoto_solver/analysis/widecoef_20261224/exact_fix.py").read().replace("return ('opt',float(base-o2[N]))","y=[F(0)]*(k)\n    for i in range(m):\n        if B[i]<k: y[B[i]]=T[i][N]\n    return [float(round(xi[j])) if isint[j] else float(F(lo[j])+y[ix[j]]) for j in range(n)]")
    g={"__name__":"e","__file__":"/home/user/enomoto_solver/analysis/widecoef_20261224/exact_fix.py"}; exec(src,g); z=g["exact"](p,x); x=z if isinstance(z,list) else None
print("X",json.dumps(x if x is None else [float(v) for v in x]))
'''
def run(s,e,*a):
    env={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}; env.update(PYTHONPATH=f"{S}/{V}/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",**e)
    try: r=subprocess.run([sys.executable,S+"/bf/witc.py",str(s),*a],env=env,capture_output=True,text=True,errors="replace",timeout=60)
    except subprocess.TimeoutExpired: return None,""
    m=re.search(r"^X (.*)$",r.stdout,re.M); return (json.loads(m[1]) if m else None),r.stderr
def one(s):
    x,_=run(s,{"ENOMOTO_MIP_NO_PRESOLVE":"1"},"x")
    if x is None: NOX.append(s); return s,None
    _,e=run(s,{"ENOMOTO_DEBUG_PRESOLVE_WITNESS":",".join(map(repr,x)),"ENOMOTO_DEBUG_PRESOLVE_WITNESS_ALL":"1",**X})
    b=[]; last=0
    seen=0
    for l in e.splitlines():
        if re.match(r"WITNESS 0 prop:",l):
            seen+=1
            if seen>1: break               # 最初の前処理だけ (後は再前処理や、部分問題の LP の前処理が混ざる)
        m=re.match(r"WITROW (\d+) (\S+): (\S+) viol (\S+) table (\S+) (\[.*\]) rhs (\S+)",l)
        if not m: continue
        if int(m[1])<last: break          # 次の前処理 (列の意味が違う)
        last=int(m[1]); v,t=float(m[4]),float(m[5]); row=eval(m[6]); rhs=float(m[7]); sc=abs(rhs)+sum(abs(a*x[k]) for k,a in row)
        if v>1e-3*max(sc,1): break          # 双対の縮約で点が変わった
        if v>1.05*t+16*2.2e-16*sc and row and len(row)>1: b.append((m[1],m[2],v,t,sc,m[6][:110],m[7]))
    return s,b
NOX=[]; n=h=0
with ThreadPoolExecutor(3) as ex:
    for s,b in ex.map(one,range(A,B)):
        n+=1
        if b: h+=1; z=b[0]; print(s,len(b),z[0],z[1],'%.1e'%z[2],'表 %.1e'%z[3],'尺度 %.1e'%z[4],z[5],z[6],flush=True)
print("end",n,h,"点なし",len(NOX))
