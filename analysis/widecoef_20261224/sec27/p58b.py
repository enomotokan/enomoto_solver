"""P58 の道筋の比べ (並列、秒は比べない)。腕: base = 直しなし、fix = 直しあり (既定)、f3 = 直し + FEASABS + ROWERR_FOLD + ROWERR_LP。
両方解けた問題はノード数・LP の反復・目的値。時間切れは少ない方のノード数の 8 割で区切って走らせ直す。p58b.py 出力 秒 並列"""
import sys,json,os,re,subprocess
from concurrent.futures import ThreadPoolExecutor
S="/tmp/claude-0/s/690987479085/scratchpad"; R="/home/user/enomoto_solver"; out,TL,J=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
ARM=dict(base=("libf0",{}),fix=("libfd",{}),f3=("libfd",dict(ENOMOTO_T_MIP_FEASABS="1",ENOMOTO_T_ROWERR_FOLD="1",ENOMOTO_T_MIP_ROWERR_LP="1")))
ns=[]
for x in json.load(open(R+"/analysis/turia_20261225/jobs5.json"))[:68]:
    if x[0] not in ns: ns.append(x[0])
def run(n,a,nl=None):
    lib,ev=ARM[a]; e={k:v for k,v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{S}/{lib}/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_MIP_THREADS="1",ENOMOTO_MIP_LOG="1",ENOMOTO_T_MIP_SEED="1",ENOMOTO_MIP_PACKALNS="0",ENOMOTO_DEBUG_BESTGUARD="1",ENOMOTO_DEBUG_FAST_FINISH="1",**ev)
    if nl: e["ENOMOTO_MIP_NODE_LIMIT"]=str(nl)
    tl=TL if not nl else TL*3
    try: r=subprocess.run([sys.executable,R+"/scripts/run_miplib_benchmark.py","--worker-ours",f"{R}/.miplib_cache/{n}.mps","--time-limit",str(tl),"--threads","1"],env=e,capture_output=True,text=True,timeout=tl*2+100,cwd="/")
    except subprocess.TimeoutExpired: return dict(status="hang")
    t=r.stderr; q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith("{")),{})
    L=lambda p:(re.findall(p,t) or [None])[-1]
    return dict(status=q.get("status"),obj=q.get("objective"),bound=q.get("bound"),nodes=q.get("nodes"),time=q.get("time"),it=L(r"lp_iters (\d+)"),ff=L(r"sent to the cleanup (\d+)"),fflog=[l[13:] for l in t.splitlines() if l.startswith("FAST_FINISH: ")][:400],rise=t.count("RISE_RESOLVE: "),nopre=t.count("solving without presolve"),rc=r.returncode)
def job(n):
    r={a:run(n,a) for a in ARM}
    if not all(v["status"]=="optimal" for v in r.values()):
        nl=max(1,int(min(v.get("nodes") or 0 for v in r.values())*.8)); r["nl"]=nl
        for a in ARM: r[a+"2"]=run(n,a,nl)
    return n,r
done={json.loads(l)[0] for l in open(out)} if os.path.exists(out) else set()
with open(out,"a") as fo, ThreadPoolExecutor(J) as ex:
    for n,r in ex.map(job,[n for n in ns if n not in done]): fo.write(json.dumps([n,r])+"\n"); fo.flush()
