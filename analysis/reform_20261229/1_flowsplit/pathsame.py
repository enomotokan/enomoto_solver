"""道筋の一致: old と new を 1T・種 1 で解き、秒と手間以外のログを頭から比べる (時間切れは短いほうの長さまで)"""
import re, subprocess, os, sys, json, glob
from concurrent.futures import ThreadPoolExecutor
R="/home/user/enomoto_solver"; S="/tmp/claude-0/s/108285539894/scratchpad"; TL="40"
sys.path.insert(0,R+"/analysis/cbcimpl_20261029")
from probs import PROBS
P=[p for p in dict.fromkeys(list(PROBS)+"beasleyC3 mc11 qnet1 khb05250 exp-1-500-5-5 p200x1188c h80x6320d tr12-30 neos-4387871-tavua neos-4738912-atrato lotsize neos-4954672-berkel 50v-10".split()) if os.path.exists(f"{R}/.miplib_cache/{p}.mps")]
def one(a):
    p,v=a; e={k:x for k,x in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(PYTHONPATH=f"{S}/{v}/python",OPENBLAS_NUM_THREADS="1",ENOMOTO_T_MIP_SEED="1",ENOMOTO_MIP_LOG="1",PYTHONHASHSEED="0")
    r=subprocess.run([sys.executable,f"{R}/analysis/rel240g_20261228/worker.py",v,f"{R}/.miplib_cache/{p}.mps",TL,"1","1e-4"],env=e,capture_output=True,text=True,cwd="/")
    open(f"{S}/pcl/{p}_{v}.txt","w").write(r.stderr)
    L=[]
    for l in r.stderr.splitlines():
        if "cut round" in l: m=re.search(r"cut round (\d+): (\d+) cuts \(of (\d+).*LP (\d+) iters\).*obj (\S+)",l); L.append(str(m.groups()) if m else l[:30])
        elif "new incumbent" in l: L.append(re.sub(r"[\d.]+s","#",l))
    try: d=json.loads(r.stdout.strip().splitlines()[-1]); o=str((d["status"],d["nodes"],d["objective"]))
    except Exception: o="ERR "+r.stdout[-200:]+r.stderr[-200:]
    return p,v,L,o
D={}
with ThreadPoolExecutor(4) as ex:
    for p,v,l,o in ex.map(one,[(p,v) for p in P for v in("old","new")]):
        D[p,v]=(l,o)
        if v=="new":
            a,oa=D[p,"old"]; k=next((i for i,(x,y) in enumerate(zip(a,l)) if x!=y),None)
            ok=k is None and ("time_limit" in oa+o or (a==l and oa==o)); k=None if ok else (k if k is not None else 0); a+=[""]; l=l+[""]; print("同じ" if ok else "違い",p,len(a),len(l),oa,o,flush=True)
            if k is not None: print("  旧",a[k][:200],"\n  新",l[k][:200],"\n  旧出力",oa,"\n  新出力",o,flush=True)
print("DONE",len(P))
