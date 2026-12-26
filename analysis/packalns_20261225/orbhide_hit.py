"""手元の MIPLIB で、直し (ORBHIDE・MERGEMAP) の有無で道筋が変わる問題を数える。同じ問題の 2 つの形を続けて回す (先後は交互)。
PKG=<置き場> [J=並列数] python3 orbhide_hit.py スレッド 秒 出力.jsonl [種 [問題,…]]"""
import json,os,subprocess,sys,re,threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R=Path(os.environ.get('REPO') or Path(__file__).resolve().parents[2]);nt,tl,out=sys.argv[1],sys.argv[2],Path(sys.argv[3]);sd=sys.argv[4] if len(sys.argv)>4 else '1';only=sys.argv[5].split(',') if len(sys.argv)>5 else None
rows=[json.loads(l) for l in open(out)] if out.exists() else [];done={(r['problem'],r['seed'],r['nt'],r['on']) for r in rows};lock=threading.Lock()
e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')};e.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=os.environ['PKG'],ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_THREADS=nt,ENOMOTO_T_MIP_SEED=sd)
def one(a):
    i,f=a
    for on in ((1,0) if (i+int(sd))%2 else (0,1)):
        if (f.stem,int(sd),int(nt),on) in done: continue
        p=subprocess.run([sys.executable,str(R/'scripts/run_miplib_benchmark.py'),'--worker-ours',str(f),'--time-limit',tl,'--threads',nt],env={**e,'ENOMOTO_MIP_ORBHIDE':str(on),'ENOMOTO_MIP_MERGEMAP':str(on)},capture_output=True,text=True,cwd='/')
        r=next((json.loads(l) for l in reversed(p.stdout.splitlines()) if l.startswith('{')),{'status':'crash'});g=lambda x:re.findall(x,p.stderr)
        row=dict(problem=f.stem,seed=int(sd),nt=int(nt),tl=float(tl),on=on,status=r['status'],obj=r.get('objective'),bound=r.get('bound'),nodes=r.get('nodes'),time=r.get('time'),restarts=len(g(r'MIP: restart \d+ \(')),hide=[int(x) for x in g(r'ORBHIDE: (\d+) columns')],lcg_drop=[int(x) for x in g(r'MERGEMAP: (\d+) learned')],cuts=g(r'by substitution: (\d+ of \d+) kept'))
        with lock:
            rows.append(row)
            with open(out,'a') as h: h.write(json.dumps(row)+'\n')
with ThreadPoolExecutor(int(os.environ.get('J','1'))) as x: list(x.map(one,[(i,f) for i,f in enumerate(sorted((R/'.miplib_cache').glob('*.mps'))) if not only or f.stem in only]))
by={}
for r in rows: by.setdefault((r['problem'],r['seed'],r['nt']),{})[r['on']]=r
for k,d in sorted(by.items()):
    if len(d)<2: continue
    a,b=d[1],d[0]
    if a['hide'] or a['lcg_drop'] or a['cuts']!=b['cuts'] or (a['status'],a['nodes'])!=(b['status'],b['nodes']): print(k,'直し',a['status'],a['obj'],a['nodes'],round(a['time'] or 0,1),'前',b['status'],b['obj'],b['nodes'],round(b['time'] or 0,1),'消',a['hide'],'節',a['lcg_drop'],'カット',a['cuts'],b['cuts'])
print('組',sum(len(d)==2 for d in by.values()),'再スタートあり',sum(1 in d and d[1]['restarts']>0 for d in by.values()))
