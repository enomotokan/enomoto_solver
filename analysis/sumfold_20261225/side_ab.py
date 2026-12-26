"""SUMSIDE の有無の比べ。同じ問題の腕を続けて直列に回す (順は 1 問ごとに逆にする)。RSS の最大も残し、13 GB を超えたら止める。
PKG=<置き場> python3 side_ab.py 出力.jsonl 種 秒 腕,腕,… 問題...   腕: 1def 1s 4def 4s 4sa 1dw 4dw 1hc 4hc (hc は DWBOUND=1hc)、d2 は既定の測り直し。まとめは --sum 出力.jsonl"""
import gzip,json,os,re,subprocess,sys,threading,time
from pathlib import Path
D=Path(__file__).resolve().parent;R=D.parents[1]
ARM={'def':{},'s':{'ENOMOTO_MIP_SUMSIDE':'1'},'sa':{'ENOMOTO_MIP_SUMSIDE':'1a'},'dw':{'ENOMOTO_MIP_DWBOUND':'1'},'hc':{'ENOMOTO_MIP_DWBOUND':'1hc'},'d2':{}}
load=lambda f:[json.loads(l) for l in open(f)] if Path(f).exists() else []
if sys.argv[1]=='--sum':
    by={}
    for r in load(sys.argv[2]): by.setdefault((r['problem'],r['seed'],r['nt'],r['tl']),{})[r['arm']]=r
    f=lambda x:'—' if x is None else f'{x:.7g}'
    for k,d in sorted(by.items()):
        print(k)
        for a,r in d.items():
            print(f"   {a:4} {r['status']:10} 秒 {r['time']:6.1f} 値 {f(r['obj'])} 下界 {f(r['bound'])} ノード {r['nodes']} RSS {r['rss']/1e6:.1f}G 渡した {len(r['raise'])} 回",'' if not r['raise'] else f"最後 {r['raise'][-1]}",r['stop'] or r['fold'] or '')
    sys.exit()
out,sd,tl,arms,P=Path(sys.argv[1]),int(sys.argv[2]),float(sys.argv[3]),sys.argv[4].split(','),sys.argv[5:]
done={(r['problem'],r['seed'],r['tl'],f"{r['nt']}{r['arm']}") for r in load(out)};L=D/'side_logs';L.mkdir(exist_ok=True)
e0={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')};e0.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=os.environ['PKG'],ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED=str(sd))
def rss(pid):
    try: return int(re.search(r'VmHWM:\s+(\d+)',open(f'/proc/{pid}/status').read())[1])
    except Exception: return 0
for i,p in enumerate(P):
    for a in (arms if (i+sd)%2 else arms[::-1]):
        if (p,sd,tl,a) in done: continue
        nt,arm=int(a[0]),a[1:];lf=L/f'{p}_s{sd}_{a}.err'
        with open(lf,'w') as ef:
            q=subprocess.Popen([sys.executable,str(R/'scripts/run_miplib_benchmark.py'),'--worker-ours',str(R/f'.miplib_cache/{p}.mps'),'--time-limit',f'{tl:g}','--threads',str(nt)],env={**e0,'ENOMOTO_MIP_THREADS':str(nt),**ARM[arm]},stdout=subprocess.PIPE,stderr=ef,text=True,cwd='/')
            box=[];t=threading.Thread(target=lambda:box.append(q.stdout.read()));t.start();mx=0;oom=False;t0=time.time()
            while q.poll() is None:
                mx=max(mx,rss(q.pid))
                if mx>13e6 or time.time()-t0>tl*1.5+300: oom=True;q.kill()
                time.sleep(.2)
            t.join()
        r=next((json.loads(l) for l in reversed(box[0].splitlines()) if l.startswith('{')),{'status':'mem/超過' if oom else 'crash'});er=lf.read_text(errors='replace')
        with gzip.open(str(lf)[:-4]+'.gz','wt') as g: g.write(er)
        lf.unlink();S=[l for l in er.splitlines() if 'SUMSIDE' in l or 'DWBOUND' in l]
        ra=[(float(m[1]),float(m[2]),float(m[3]),float(m[4])) for l in S if (m:=re.search(r'bound (\S+) above the main bound (\S+), child work ([\d.]+)s \(([\d.]+)s\)',l))]
        row=dict(problem=p,seed=sd,tl=tl,nt=nt,arm=arm,status=r['status'],obj=r.get('objective'),bound=r.get('bound'),nodes=r.get('nodes'),time=r.get('time') or tl,root_bound=r.get('root_bound'),rss=mx,wall=round(time.time()-t0,1),fold=next((l for l in S if 'fold' in l or ' -> ' in l),None),**{'raise':ra},stop=next((l for l in S if 'stopped' in l),None),child=next((l for l in S if 'child ' in l and 'stopped' not in l and 'above' not in l),None))
        open(out,'a').write(json.dumps(row,ensure_ascii=False)+'\n');print(p,a,row['status'],row['obj'],row['bound'],row['nodes'],round(row['time'],1),f"{mx/1e6:.1f}G",row['stop'] or '',flush=True)
