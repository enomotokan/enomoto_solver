"""FEASABS の数え (1T・種 1、4 並列、秒は比べない): fa.py 出力 一覧 問題の置き場 秒"""
import sys,json,os,re,subprocess
from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/791432708103/scratchpad'; R='/home/user/enomoto_solver'; out,lst,C,tl=sys.argv[1:5]
ns=open(lst).read().split(); fs={x.split('.mps')[0]:C+'/'+x for x in os.listdir(C) if '.mps' in x}
def job(n):
    e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    e.update(PYTHONPATH=S+'/fapkg',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS=os.environ['TH'],ENOMOTO_T_MIP_SEED='1',ENOMOTO_DEBUG_FEASABS='1')
    try: r=subprocess.run([sys.executable,R+'/scripts/run_miplib_benchmark.py','--worker-ours',fs[n],'--time-limit',tl,'--threads',os.environ['TH']],env=e,capture_output=True,text=True,timeout=int(tl)*2+100,cwd='/')
    except subprocess.TimeoutExpired: return n,dict(st='hang')
    t=r.stderr+r.stdout; st=re.findall(r'"status": "(\w+)"',r.stdout)
    ov=[(float(a),float(b),c=='true',float(s)) for a,b,c,s in re.findall(r'FEASABS: over viol (\S+) polished (\S+) fixed (\w+) .*? (\S+)s\n',t)]
    return n,dict(st=(st or ['?'])[-1],ok=t.count('FEASABS: ok'),unmapped=t.count('FEASABS: unmapped'),why={w:t.count('FEASABS: unmapped '+w) for w in ('component','hnf','no-chain','no-outer-level','size')},mis=re.findall(r'FEASABS: mismatch (.*)',t),over=ov)
done={json.loads(l)[0] for l in open(out)} if os.path.exists(out) else set()
with ThreadPoolExecutor(int(os.environ['PAR'])) as ex, open(out,'a') as f:
    for r in ex.map(job,[n for n in ns if n not in done and n in fs]): f.write(json.dumps(r)+'\n'); f.flush()
