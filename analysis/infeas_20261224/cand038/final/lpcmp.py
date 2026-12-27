"""LP (Netlib) と MIPLIB の LP 緩和を 2 つの版で解き、状態・値・元の行の破れを並べる。
使い方: lpcmp.py 出力 上限秒 スレッド 並列 版A 版B 解法,… MPS…   (1 走 1 プロセス。版は $S の下の名前)"""
import json,os,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
S="/tmp/claude-0/s/879952414304/scratchpad"
if sys.argv[1]=="relax":
    import highspy
    h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(sys.argv[2]); n=h.getNumCol()
    lp=h.getLp()
    if len(lp.integrality_):
        for j in range(n): h.changeColIntegrality(j,highspy.HighsVarType.kContinuous)
    h.writeModel(sys.argv[3]); h.setOptionValue("time_limit",float(sys.argv[4])); h.clearSolver(); h.readModel(sys.argv[3]); h.run()
    print("OUT "+json.dumps([h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value])); sys.exit()
if sys.argv[1]=="one":
    from enomoto_solver import Model
    import highspy, numpy as np
    M=Model(); M.readModel(sys.argv[2]); t=time.time(); s=M.solve(lp_solver=sys.argv[3],threads=int(sys.argv[5]),time_limit=float(sys.argv[4])); t=time.time()-t
    r=dict(st=s.status,obj=s.objective if s.status=="optimal" else None,t=round(t,2))
    if s.status=="optimal":
        h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(sys.argv[2]); lp=h.getLp()
        d={v.name:v.value for v in M.variables}; x=np.array([d[k] for k in lp.col_names_])
        A=lp.a_matrix_; st=np.array(A.start_); ix=np.array(A.index_); va=np.array(A.value_); m=lp.num_row_
        act=np.zeros(m); big=np.ones(m); ab=np.zeros(m)
        if A.format_==highspy.MatrixFormat.kColwise: col=np.repeat(np.arange(lp.num_col_),np.diff(st)); row=ix
        else: row=np.repeat(np.arange(m),np.diff(st)); col=ix
        np.add.at(act,row,va*x[col]); np.add.at(ab,row,abs(va*x[col])); np.maximum.at(big,row,abs(va))
        lo,up=np.array(lp.row_lower_),np.array(lp.row_upper_)
        v=np.maximum(np.maximum(lo-act,act-up),0); rh=np.maximum(np.where(np.isfinite(lo),abs(lo),0),np.where(np.isfinite(up),abs(up),0))
        cv=np.maximum(np.maximum(np.array(lp.col_lower_)-x,x-np.array(lp.col_upper_)),0)
        i=int(np.argmax(v/big)) if m else 0
        r.update(viol=float(v.max(initial=0)),rel=float((v/big).max(initial=0)),row=[float(v[i]),float(big[i]),float(rh[i]),float(ab[i])] if m else None,col=float(cv.max(initial=0)))
    print("OUT "+json.dumps(r)); sys.exit()
out,tl,th,par,va,vb,ms=sys.argv[1:8]; F=sys.argv[8:]
def run(a,v=None):
    e={k:x for k,x in os.environ.items() if not k.startswith("ENOMOTO_")}; e["OPENBLAS_NUM_THREADS"]="1"
    if v: e["PYTHONPATH"]=f"{S}/{v}/python"
    try: o=subprocess.run([sys.executable,__file__,*a],env=e,cwd="/",capture_output=True,text=True,errors="replace",timeout=float(tl)*3+120)
    except subprocess.TimeoutExpired: return {"st":"HANG"}
    l=[x for x in o.stdout.split("\n") if x.startswith("OUT ")]
    return json.loads(l[-1][4:]) if l else {"st":"CRASH","err":o.stderr[-300:]}
def f(p):
    n=os.path.basename(p); q=f"{S}/lp38/tmp/{n.split('.mps')[0]}.mps"; h=run(["relax",p,q,tl]); R={"p":n,"highs":h}
    for m in ms.split(","):
        for v in (va,vb): R[m+"/"+v]=run(["one",q,m,tl,th],v)
    if os.path.exists(q): os.remove(q)
    return R
fo=open(out,"w")
with ThreadPoolExecutor(int(par)) as ex:
    for R in ex.map(f,F):
        fo.write(json.dumps(R)+"\n"); fo.flush()
        for m in ms.split(","):
            a,b=R[m+"/"+va],R[m+"/"+vb]
            if a["st"]!=b["st"] or a["st"] in("CRASH","HANG","not_solved") or (a.get("obj") is not None and abs(a["obj"]-b["obj"])>1e-6*max(1,abs(a["obj"]))): print("違い",R["p"],m,R["highs"],a,b,flush=True)
print("LPCMP_END",len(F))
