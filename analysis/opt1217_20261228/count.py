"""1T・20 秒で既定と 3 つの札の入 (1bc) のログから、暫定解を切ると捨てたカット・目的の列の締め・CUTINF の数を取る (3 本並行、秒は比べない)"""
import glob,os,re,subprocess,sys,json
from concurrent.futures import ThreadPoolExecutor as E
P='/home/user/es_v/objcol5'; C='/home/user/enomoto_solver/.miplib_cache/'
F=dict(ENOMOTO_MIP_ROOT_OBJCOL='1',ENOMOTO_MIP_CUTINC_BOX='1',ENOMOTO_MIP_CUTINF_INC='1'); out=os.path.dirname(os.path.abspath(__file__))+'/count.jsonl'
def one(a):
    p,n=a; e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    e.update(PYTHONPATH=P+'/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_LOG='1',**(F if n=='on' else {}))
    try: q=subprocess.run([sys.executable,P+'/scripts/run_miplib_benchmark.py','--worker-ours',C+p+'.mps','--time-limit','20','--threads','1'],env=e,capture_output=True,text=True,cwd='/',timeout=200)
    except subprocess.TimeoutExpired: return dict(p=p,arm=n,status='kill')
    L=q.stderr; r=[json.loads(l) for l in q.stdout.splitlines() if l.startswith('{')]; r=r[-1] if r else {}
    c=re.findall(r'cuts violated by the incumbent \(all threads\): incumbent inside the bounds (\d+), outside (\d+)',L)
    ob=re.findall(r'ROOT_OBJCOL: round \d+: .*?: (\d+) objective columns tightened \((\d+) implied',L)
    return dict(p=p,arm=n,status=r.get('status'),obj=r.get('objective'),bound=r.get('bound'),nodes=r.get('nodes'),time=r.get('time'),root=r.get('root_bound'),inside=int(c[-1][0]) if c else None,outside=int(c[-1][1]) if c else None,objcol=len(ob),objimp=sum(int(b) for a,b in ob),cutinf=len(re.findall('CUTINF_INC: no solution',L)),cutinf_np=len(re.findall('CUTINF: the cut LP is infeasible; not proved',L)))
ps=sorted(os.path.basename(f)[:-4] for f in glob.glob(C+'*.mps') if '__q' not in f)
with E(3) as ex, open(out,'w') as g:
    for r in ex.map(one,[(p,a) for p in ps if not re.match('ex9|ex10|enlight_hard',p) for a in ('def','on')]): g.write(json.dumps(r)+'\n'); g.flush()
