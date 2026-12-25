"""3 つ (FEASABS+ROWERR_FOLD+ROWERR_LP) を入れた普通の fuzz (ffcount.py を写したもの。腕 1=3 つ、0=既定): ff3.py 1|4 件数 版 [並列]。fuzz ごとに [確かめに落ちた回, 直した後に目的値が相対 1e-6 より動いた回, 最大の相対の動き, 許した回] と fuzz の結びの行。
同じ fuzz を既定でも回し、食い違いの数を比べる"""
import sys,os,glob,subprocess,re
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/690987479085/scratchpad'; R='/home/user/enomoto_solver/scripts/'
th,N,pk=sys.argv[1:4]; J=int(sys.argv[4]) if len(sys.argv)>4 else 4
jobs=[('lp_fuzz_vs_highs.py',a) for a in (['3000','simplex'],['2000','auto'],['1500','ipm_crossover'])] if th=='1' else []
jobs+=[(os.path.basename(f),[N]) for f in sorted(glob.glob(R+'mip_fuzz_*.py'))]
def run(j):
    f,a,d=j; e={**{k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')},'PYTHONPATH':f'{S}/{pk}/python','OPENBLAS_NUM_THREADS':'1','ENOMOTO_MIP_THREADS':th,'FUZZ_THREADS':th,'ENOMOTO_MIP_REL_GAP':'1e-9','ENOMOTO_MIP_PACKALNS':'0','ENOMOTO_DEBUG_FAST_FINISH':'1',**({k:'1' for k in ('ENOMOTO_T_MIP_FEASABS','ENOMOTO_T_ROWERR_FOLD','ENOMOTO_T_MIP_ROWERR_LP')} if d=='1' else {})}
    p=f'{S}/fa/ff3_{th}_{f}_{a[-1]}_{d}'
    with open(p+'.out','w') as o:
        q=subprocess.Popen([sys.executable,R+f,*a],env=e,stdout=o,stderr=subprocess.PIPE,text=True,errors='replace',cwd='/')
        c=acc=mv=0; mx=0.0
        for l in q.stderr:
            if '-> cleanup' in l: c+=1
            elif '-> accepted' in l: acc+=1
            elif 'FAST_FINISH: after' in l:
                m=re.search(r'objective (\S+) -> Some\((\S+)\)',l)
                if m:
                    z,w=map(float,m.groups()); r=abs(z-w)/max(1,abs(z)); mx=max(mx,r); mv+=r>1e-6
        q.wait()
    o=[l for l in open(p+'.out').read().strip().splitlines()]
    return f'{f} {a} 3つ={d} rc={q.returncode} 落ち {c} 動いた {mv} 最大 {mx:.2e} 許し {acc} | '+' / '.join(l[:150] for l in o[-1:])
with ThreadPoolExecutor(J) as ex:
    for l in ex.map(run,[(f,a,d) for f,a in jobs for d in '10']): print(l,flush=True)
