# 150 問 (unb.py) で LCGCREEP の 1・1m・1n を続けて回し、答え・秒・最大 RSS・遠さの条件が働いた回数を取る: python3 creepfar150.py <スレッド数> <出力> <作業木>
import subprocess,sys,os,time,json,re,tempfile
D=os.path.dirname(os.path.abspath(__file__)); th,out,B=sys.argv[1:4]; A=['1','1m','1n']
with open(out,'w') as f:
    for s in range(150):
        for k in range(3):
            a=A[(k+s)%3]; e=tempfile.TemporaryFile('w+')
            env={x:v for x,v in os.environ.items() if not x.startswith('ENOMOTO_')}; env.update(PYTHONPATH=B+'/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_LCGCREEP=a,ENOMOTO_MIP_LOG='1')
            t=time.time(); q=subprocess.Popen(['timeout','280','python3',D+'/unb.py',th,str(s)],env=env,stdout=subprocess.PIPE,stderr=e,text=True)
            o=[l for l in q.stdout.read().split('\n') if re.match(rf'{s} \S',l)]; _,st,ru=os.wait4(q.pid,0); dt=time.time()-t; e.seek(0); L=e.read()
            f.write(json.dumps(dict(s=s,a=a,th=th,st=' '.join(o[:1])[len(str(s))+1:],rc=st>>8,t=round(dt,2),mb=ru.ru_maxrss//1024,far=L.count('LCGCREEP (search, far'),base=L.count('LCGCREEP (')-L.count('LCGCREEP (search, far')))+'\n'); f.flush()
R=[json.loads(l) for l in open(out)]
for a in A:
    X=[r for r in R if r['a']==a]; print(th,a,'秒の合計',round(sum(r['t'] for r in X),1),'最大 MB',max(r['mb'] for r in X),'働いた問題',[r['s'] for r in X if r['far']],'rc≠0',[r['s'] for r in X if r['rc']])
S={}; [S.setdefault(r['s'],set()).add(r['st']) for r in R]; print('答えの違い',{s:v for s,v in S.items() if len(v)>1})
