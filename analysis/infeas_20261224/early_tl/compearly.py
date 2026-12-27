"""成分に分かれる問題で、上限より前に時間切れで終わる走を数える (1T): compearly.py 上限秒 出力.jsonl
手元の MPS のうち成分に分かれるものと、違う小さい問題 2〜4 個を行の番号をずらしてつないだ問題。"""
import sys,os,glob,json,random,subprocess,re
from concurrent.futures import ThreadPoolExecutor
S="/tmp/claude-0/s/879952414304/scratchpad"; C="/home/user/enomoto_solver/.miplib_cache"; TL=sys.argv[1]
def one(m,extra={}):
    e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}; e.update(PYTHONPATH=S+"/v38/python",ENOMOTO_MIP_LOG="1",ENOMOTO_MIP_THREADS="1",OPENBLAS_NUM_THREADS="1",**extra)
    try: r=subprocess.run([sys.executable,S+"/hb4/scripts/run_miplib_benchmark.py","--worker-ours",m,"--time-limit",TL,"--threads","1"],env=e,cwd="/",capture_output=True,text=True,errors="replace",timeout=float(TL)*3+120)
    except subprocess.TimeoutExpired: return dict(p=os.path.basename(m),status="timeout")
    o=[l for l in r.stdout.splitlines() if l.startswith("{")]; d=json.loads(o[-1]) if o else dict(status="crash",rc=r.returncode)
    k=re.findall(r"COMPSPLIT: \d+ shape groups.* of (\d+) components()",r.stderr)
    return dict(p=os.path.basename(m),status=d.get("status"),time=d.get("time"),obj=d.get("objective"),bound=d.get("bound"),comps=k[:3])
def join(names,out):
    import highspy,numpy as np
    H=highspy.Highs(); H.setOptionValue("output_flag",False); inf=highspy.kHighsInf; co=ro=0
    for n in names:
        h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(f"{C}/{n}.mps"); l=h.getLp(); a=l.a_matrix_
        sg=1 if l.sense_==highspy.ObjSense.kMinimize else -1; nc,nr=l.num_col_,l.num_row_
        H.addVars(nc,np.array(l.col_lower_),np.array(l.col_upper_)); H.changeColsCost(nc,np.arange(co,co+nc,dtype=np.int32),sg*np.array(l.col_cost_))
        it=list(l.integrality_) or [highspy.HighsVarType.kContinuous]*nc
        for j,t in enumerate(it):
            if t==highspy.HighsVarType.kInteger: H.changeColIntegrality(co+j,t)
        rows=[([],[]) for _ in range(nr)]; st,ix,va=list(a.start_),list(a.index_),list(a.value_)
        if a.format_==highspy.MatrixFormat.kColwise:
            for j in range(nc):
                for q in range(st[j],st[j+1]): rows[ix[q]][0].append(co+j); rows[ix[q]][1].append(va[q])
        else:
            for i in range(nr): rows[i]=([co+c for c in ix[st[i]:st[i+1]]],va[st[i]:st[i+1]])
        for i,(c,v) in enumerate(rows): H.addRow(l.row_lower_[i],l.row_upper_[i],len(c),np.array(c,dtype=np.int32),np.array(v))
        co+=nc
    H.writeModel(out)
if __name__=="__main__":
    out=open(sys.argv[2],"w"); J=f"{S}/joined"; os.makedirs(J,exist_ok=True)
    small=[n for n in "pk1 mas74 mas76 noswot gen-ip002 gen-ip054 markshare_4_0 neos5 timtab1 roll3000 p200x1188c mik-250-20-75-4 bppc4-08 ran14x18-disj-8 swath1 assign1-5-8 h80x6320d eil33-2 mc11 neos-911970".split() if os.path.exists(f"{C}/{n}.mps")]
    r=random.Random(5); L=[]
    for i in range(24):
        ns=r.sample(small,r.randint(2,4)); p=f"{J}/j{i}__{'__'.join(ns)}.mps"
        if not os.path.exists(p): join(ns,p)
        L.append(p)
    L+=[p for p in sorted(glob.glob(C+"/*.mps")) if os.path.getsize(p)<4e7]
    with ThreadPoolExecutor(3) as ex:
        for d in ex.map(one,L): out.write(json.dumps(d)+"\n"); out.flush()
    R=[json.loads(l) for l in open(sys.argv[2])]; M=[d for d in R if any(int(k[0])>1 for k in d.get("comps",[]))]
    e=[d for d in M if d["status"]=="time_limit" and d["time"]<0.95*float(TL)]
    print("走",len(R),"成分に分かれた",len(M),"うち時間切れ",sum(d["status"]=="time_limit" for d in M),"上限の 95% より前の時間切れ",len(e))
    for d in e: print(d)
    print("全体で早い時間切れ",[(d["p"],round(d["time"],1)) for d in R if d["status"]=="time_limit" and d["time"]<0.95*float(TL)])
