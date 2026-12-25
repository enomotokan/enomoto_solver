"""bp59 の誤った最適の率。PKG=<置き場> python3 bp59_rate.py 札 種の範囲(1-20) [変数=値 …] (4T・60 秒・1 本ずつ、bp59_rate.jsonl に足す)"""
import json,os,subprocess,sys
from pathlib import Path
D=Path(__file__).resolve().parent;tag,rg=sys.argv[1:3];ex=dict(a.split('=',1) for a in sys.argv[3:]);a,b=map(int,rg.split('-'));pkg=os.environ['PKG'];pb=os.environ.get('PB','bp59');n=w=t=0
e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')};e.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=pkg,ENOMOTO_MIP_THREADS='4',ENOMOTO_MIP_LOG='1',**ex)
for s in range(a,b+1):
    e['ENOMOTO_T_MIP_SEED']=str(s)
    p=subprocess.run([sys.executable,str(D.parents[1]/'scripts/run_miplib_benchmark.py'),'--worker-ours',f'/home/user/bp_mps/{pb}.mps','--time-limit','60','--threads','4'],env=e,capture_output=True,text=True,cwd='/')
    r=json.loads([l for l in p.stdout.splitlines() if l.startswith('{')][-1]);n+=1;wr=r['status']=='optimal' and r['objective']>17.5 and pb=='bp59';w+=wr;t+=r['status']=='time_limit'
    if wr: open(f"{os.environ['ERR']}/{tag}_{s}.err",'w').write(p.stderr)
    with open(D/'bp59_rate.jsonl','a') as f: f.write(json.dumps(dict(tag=tag,problem=pb,seed=s,env=ex,pkg=Path(pkg).name,wrong=wr,**{k:r.get(k) for k in('status','objective','bound','nodes','time')}))+'\n')
    print(tag,s,r['status'],r['objective'],r['bound'],r['nodes'],round(r['time'],1),'誤り' if wr else '',flush=True)
    if w>=int(os.environ.get('STOPW','99')): break  # 誤りが STOPW 回出たら打ち切る
print(tag,'走',n,'誤り',w,'時間切れ',t)
