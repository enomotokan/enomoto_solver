"""P58 で、誤答の直し 3 つ (ORBROWS・ORBHIDE・MERGEMAP) の有無を比べる。先に直しあり (on) を回し、ログにオービトープも直しの行も出ない問題は
直しの当たる所がないので「前の形」(off) を省く。ただし 60 秒以内に解けた問題は、省いてよいことの確かめとして 1T では off も回す。
PKG=<置き場> [J=並列数] python3 fix_p58.py スレッド 種 出力.jsonl [問題,…]  (続きから回る。まとめは --sum 出力.jsonl)"""
import json,math,os,re,subprocess,sys,threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R=Path(__file__).resolve().parents[2]
def load(f): return [json.loads(l) for l in open(f)] if Path(f).exists() else []
if sys.argv[1]=='--sum':
    by={}
    for r in load(sys.argv[2]): by.setdefault((r['nt'],r['seed'],r['problem']),{})[r['arm']]=r
    for nt,sd in sorted({k[:2] for k in by}):
        g=[(k[2],d) for k,d in sorted(by.items()) if k[:2]==(nt,sd)];L=[];n={'on':0,'off':0};diff=0
        print(f'{nt}T 種 {sd}: {len(g)} 問、直しの当たる所あり',sum(bool(d["on"]["hit"]) for _,d in g))
        for p,d in g:
            a=d['on'];b=d.get('off',a);n['on']+=a['status']=='optimal';n['off']+=b['status']=='optimal'
            if 'off' not in d: L.append(0.);continue
            same=nt==1 and (a['status'],a['nodes'],a['obj'])==(b['status'],b['nodes'],b['obj']) and a['status']!='time_limit'
            x=0. if same or not a['hit'] else math.log((a['time']+10)/(b['time']+10));L.append(x)
            if not a['hit'] and nt==1 and not same and a['status']!='time_limit': print('   !! 当たる所がないのに違う',p,a['nodes'],b['nodes'])
            if a['hit']: diff+=not same;print(f"    {p:24} {'同じ' if same else '違う'} 直し {a['status']} {a['obj']} {a['nodes']} {a['time']:.1f}s | 前 {b['status']} {b['obj']} {b['nodes']} {b['time']:.1f}s 比 {math.exp(x):.2f} {a['hit']}")
        m=sum(L)/len(L);s=(sum((x-m)**2 for x in L)/max(1,len(L)-1)/len(L))**.5
        print(f"  道筋の違う (4T では当たる所のある) 問題 {diff}、(秒+10) の比 直し/前 {math.exp(m):.4f} ({math.exp(m-1.96*s):.4f}〜{math.exp(m+1.96*s):.4f})、解けた 直し {n['on']} 前 {n['off']}")
    sys.exit()
sys.path.insert(0,str(R/'scripts'));import run_miplib_benchmark as rb
nt,sd,out=int(sys.argv[1]),int(sys.argv[2]),Path(sys.argv[3]);rows=load(out);lock=threading.Lock()
P=list(dict.fromkeys(j[0] for j in json.load(open(R/'analysis/restartinc_20261222/jobs_p58t1.json'))))
if len(sys.argv)>4: P=[p for p in P if p in sys.argv[4].split(',')]
env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')};env.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=os.environ['PKG'],ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_THREADS=str(nt),ENOMOTO_T_MIP_SEED=str(sd))
OFF=dict(ENOMOTO_MIP_ORBROWS='0',ENOMOTO_MIP_ORBHIDE='0',ENOMOTO_MIP_MERGEMAP='0')
def run(p,arm):
    r=next((r for r in rows if (r['problem'],r['seed'],r['nt'],r['arm'])==(p,sd,nt,arm)),None)
    if r: return r
    q=subprocess.run([sys.executable,str(R/'scripts/run_miplib_benchmark.py'),'--worker-ours',str(rb.fetch(p,R/'.miplib_cache')),'--time-limit','300','--threads',str(nt)],env={**env,**(OFF if arm=='off' else {})},capture_output=True,text=True,cwd='/')
    r=next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith('{')),{'status':'crash'});g=lambda x:len(re.findall(x,q.stderr))
    hit={k:v for k,v in dict(orb=g(r'MIP: orbitopes [1-9]|[1-9]\d* full orbitopes|packing orbitopes|ORBGRP: [1-9]|twins as orbitopes'),hide=g(r'ORBHIDE: [1-9]'),lcg=g(r'MERGEMAP: [1-9]')).items() if v}
    r=dict(problem=p,seed=sd,nt=nt,arm=arm,status=r['status'],obj=r.get('objective'),bound=r.get('bound'),nodes=r.get('nodes'),time=r.get('time') or 300.,hit=hit)
    with lock:
        rows.append(r);open(out,'a').write(json.dumps(r)+'\n');print(p,arm,r['status'],r['nodes'],round(r['time'],1),hit,flush=True)
    return r
def one(p):
    a=run(p,'on')
    if a['hit'] or (nt==1 and a['time']<60): run(p,'off')
with ThreadPoolExecutor(int(os.environ.get('J','1'))) as x: list(x.map(one,P))
print('済み')
