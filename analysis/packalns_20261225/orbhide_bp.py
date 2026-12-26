"""箱詰めの遅れが ORBHIDE によるものか: 同じ版で切替えだけを変えて比べる (4T・60 秒・1 本ずつ、同じ (問題, 種) の腕は続けて、順は交互)。
PKG=<置き場> python3 orbhide_bp.py 出力.jsonl 種の範囲(0-5) スレッド 腕(名前:変数=値,…;…) 問題...   済んだ走は飛ばす。まとめ: python3 orbhide_bp.py --sum 出力.jsonl"""
import json,math,os,subprocess,sys,re
from pathlib import Path
R=Path(__file__).resolve().parents[2]
def summ(f):
    d={}
    T=json.loads(Path(__file__).with_name('bp_true.json').read_text())
    for r in map(json.loads,open(f)):
        t=T[r['problem']];r['wrong']=(r['bound'] is not None and r['bound']>t+.5) or (r['status']=='optimal' and r['objective']>t+.5);d[(r['problem'],r['seed'],r['nt'],r['arm'])]=r
    arms=sorted({k[3] for k in d});base=arms[0]
    for nt in sorted({k[2] for k in d}):
        for a in arms[1:]:
            ks=sorted({k[:2] for k in d if k[2]==nt and k[3]==a and k[:2]+(nt,base) in d});lg={}
            for p,s in ks:
                x,y=d[(p,s,nt,base)],d[(p,s,nt,a)]
                if x['wrong'] or y['wrong']: continue
                lg.setdefault(p,[]).append(math.log((y['time']+10)/(x['time']+10)))
            v=[sum(l)/len(l) for l in lg.values()];m=sum(v)/len(v);sd=(sum((q-m)**2 for q in v)/max(len(v)-1,1)/len(v))**.5
            print(f"{nt}T {a}/{base}: 組 {len(ks)} 問題 {len(v)} (秒+10) の比 {math.exp(m):.3f} (目安の 95% 区間 {math.exp(m-1.96*sd):.3f}〜{math.exp(m+1.96*sd):.3f}、問題ごとの平均から)")
            for q in (base,a): print('   ',q,'解けた',sum(d[k+(nt,q)]['status']=='optimal' and not d[k+(nt,q)]['wrong'] for k in ks),'誤り',sum(d[k+(nt,q)]['wrong'] for k in ks),'秒の和',round(sum(d[k+(nt,q)]['time'] for k in ks)))
            for p,l in sorted(lg.items(),key=lambda t:-sum(t[1])/len(t[1])): print(f"    {p:9} {math.exp(sum(l)/len(l)):.2f} ",*[f"{d[(p,s,nt,base)]['time']:.0f}/{d[(p,s,nt,a)]['time']:.0f}" for q,s in ks if q==p])
if sys.argv[1]=='--sum': summ(sys.argv[2]);sys.exit()
out=Path(sys.argv[1]);a,b=map(int,sys.argv[2].split('-'));nt=sys.argv[3];arms=[(x.split(':')[0],dict(v.split('=',1) for v in x.split(':')[1].split(',') if v)) for x in sys.argv[4].split(';')];D=Path('/home/user/mf_mps')
true=json.loads(Path(__file__).with_name('bp_true.json').read_text())  # 専用の全探索の値 (bpx.py)
rows=[json.loads(l) for l in open(out)] if out.exists() else [];done={(r['problem'],r['seed'],r['nt'],r['arm']) for r in rows};n=0
for s in range(a,b+1):
    for p in sys.argv[5:]:
        n+=1
        for arm,ex in (arms if n%2 else arms[::-1]):
            if (p,s,int(nt),arm) in done: continue
            e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')};e.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=os.environ['PKG'],ENOMOTO_MIP_THREADS=nt,ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED=str(s),**ex)
            q=subprocess.run([sys.executable,str(R/'scripts/run_miplib_benchmark.py'),'--worker-ours',str(D/f'{p}.mps'),'--time-limit','60','--threads',nt],env=e,capture_output=True,text=True,cwd='/')
            r=json.loads([l for l in q.stdout.splitlines() if l.startswith('{')][-1]);t=true.get(p)
            wr=t is not None and ((r['status']=='optimal' and r['objective']>t+.5) or (r.get('bound') is not None and r['bound']>t+.5))
            rec=dict(problem=p,seed=s,nt=int(nt),arm=arm,env=ex,pkg=Path(os.environ['PKG']).name,true=t,wrong=wr,hide=re.findall(r'ORBHIDE: [^\n]*',q.stderr),orb=re.findall(r'MIP: orbitopes \d+: [^\n]*',q.stderr),restarts=len(re.findall(r'(?:TREE|ROOT|root) restart',q.stderr)),**{k:r.get(k) for k in('status','objective','bound','nodes','time')})
            with open(out,'a') as f: f.write(json.dumps(rec,ensure_ascii=False)+'\n')
            print(p,s,arm,r['status'],r['objective'],r['bound'],r['nodes'],round(r['time'],1),'誤り' if wr else '',flush=True)
