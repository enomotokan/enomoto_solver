"""P58 の道筋の比べ (1T・種 1、4 並列。秒は比べない): 同じ release で、widecoef の直しを全部切った側 (off) と既定 (on)。
300 秒で両方解けた問題はノード数・LP の反復・目的値。時間切れは、少ない方のノード数の 9 割で区切って両方を走らせ直し、下界・暫定解・LP の反復も比べる"""
import sys,json,os,re,subprocess
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/791432708103/scratchpad'; R='/home/user/enomoto_solver'; C=R+'/.miplib_cache/'
ns=open(S+'/p58.lst').read().split(); fs={x.split('.mps')[0]:C+x for x in os.listdir(C)}; out=sys.argv[1]
OFF=dict(ENOMOTO_T_ROWERR='0',ENOMOTO_T_AXPY_KEEP='0',ENOMOTO_T_MIP_INFCHK='0',ENOMOTO_T_LPCHECK='0',ENOMOTO_T_MIP_ROUND_ERR='0',ENOMOTO_T_MIP_LEAFINF='0')
def run(n,arm,nl=None):
    e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    e.update(PYTHONPATH=S+'/pathpkg',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_DEBUG_ROWERR='1',ENOMOTO_DEBUG_AXPY_KEEP='1',ENOMOTO_DEBUG_LPCHECK='1')
    if arm=='off': e.update(OFF)
    if nl: e['ENOMOTO_MIP_NODE_LIMIT']=str(nl)
    tl=300 if not nl else 900
    try: r=subprocess.run([sys.executable,R+'/scripts/run_miplib_benchmark.py','--worker-ours',fs[n],'--time-limit',str(tl),'--threads','1'],env=e,capture_output=True,text=True,timeout=tl*2+100,cwd='/')
    except subprocess.TimeoutExpired: return dict(status='hang')
    t=r.stderr+r.stdout; res=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith('{')),{})
    L=lambda p:(re.findall(p,t) or [None])[-1]
    return dict(status=res.get('status'),obj=res.get('objective',res.get('obj')),time=res.get('time'),res=L(r'Result: (.*?) \('),nodes=L(r'nodes +(\d+) open'),it=L(r'lp_iters (\d+)'),rowerr=L(r'ROWERR end: (.*)'),axpy=t.count('AXPY_KEEP:'),lpchk=t.count('LPCHECK: doubtful'),infchk=t.count('INFCHK:'))
done={json.loads(l)[0] for l in open(out)} if os.path.exists(out) else set()
def job(n):
    a,b=run(n,'off'),run(n,'on'); r=dict(off=a,on=b)
    if not (a['status']==b['status']=='optimal'):
        k=[int(x.get('nodes') or 0) for x in (a,b)]
        nl=max(1,int(min(k)*0.9)); r.update(nl=nl,off2=run(n,'off',nl),on2=run(n,'on',nl))
    return n,r
with open(out,'a') as fo, ThreadPoolExecutor(4) as ex:
    for n,r in ex.map(job,[n for n in ns if n not in done]): fo.write(json.dumps([n,r])+'\n'); fo.flush()
