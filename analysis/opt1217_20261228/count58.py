"""python3 count58.py <スレッド> <同時> <秒>: P58 の ×1・q1・q2 (種 1) で既定と 3 つの札の入 (1bc) のログから、暫定解を切ると捨てたカット・目的の列の締め・CUTINF の数を取る (3 本並行、秒は比べない)"""
import glob,os,re,subprocess,sys,json
from concurrent.futures import ThreadPoolExecutor as E
P='/home/user/es_v/oc7'; C='/home/user/enomoto_solver/.miplib_cache/'
F=dict(ENOMOTO_MIP_ROOT_OBJCOL='1',ENOMOTO_MIP_CUTINC_BOX='1',ENOMOTO_MIP_CUTINF_INC='1'); out=os.path.dirname(os.path.abspath(__file__))+'/count58.jsonl'
T,J,TL=sys.argv[1:4]
def one(a):
    p,n=a; e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    e.update(PYTHONPATH=P+'/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_LOG='1',**(F if n=='on' else {}))
    try: q=subprocess.run([sys.executable,P+'/scripts/run_miplib_benchmark.py','--worker-ours',C+p+'.mps','--time-limit',TL,'--threads',T],env=e,capture_output=True,text=True,cwd='/',timeout=200)
    except subprocess.TimeoutExpired: return dict(p=p,T=T,arm=n,status='kill')
    L=q.stderr; r=[json.loads(l) for l in q.stdout.splitlines() if l.startswith('{')]; r=r[-1] if r else {}
    c=re.findall(r'cuts violated by the incumbent \(all threads\): incumbent inside the bounds (\d+), outside (\d+)',L)
    ob=re.findall(r'ROOT_OBJCOL: round \d+: .*?: (\d+) objective columns tightened \((\d+) implied',L)
    return dict(p=p,T=T,arm=n,status=r.get('status'),obj=r.get('objective'),bound=r.get('bound'),nodes=r.get('nodes'),time=r.get('time'),root=r.get('root_bound'),inside=int(c[-1][0]) if c else None,outside=int(c[-1][1]) if c else None,objcol=len(ob),objimp=sum(int(b) for a,b in ob),cutinf=len(re.findall('CUTINF_INC: no solution',L)),cutinf_np=len(re.findall('CUTINF: the cut LP is infeasible; not proved',L)))
ps=list(dict.fromkeys(x[0] for x in json.load(open('/home/user/enomoto_solver/analysis/infeas_20261224/jobs_p58_t1_s1.json'))))
done={(r['p'],r['T'],r['arm']) for r in map(json.loads,open(out))} if os.path.exists(out) else set()
with E(int(J)) as ex, open(out,'a') as g:
    for r in ex.map(one,[(p+q,a) for p in ps for q in ('','__q1','__q2') for a in (('def','on') if T=='1' else ('on',)) if (p+q,T,a) not in done]): g.write(json.dumps(r)+'\n'); g.flush()
