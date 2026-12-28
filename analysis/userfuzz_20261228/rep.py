# 遅くなった種を 1 問ずつ交互に n 回くり返す: rep.py スレッド A B 出力
import json,sys,os,subprocess,glob,statistics as st
S='/tmp/claude-0/s/531903760888/scratchpad'; th=sys.argv[1]  # 腕と one_u.py の置き場
def L(p): return {d['s']:d for f in sorted(glob.glob(p)) for d in map(json.loads,open(f))}
A,B=L(sys.argv[2]),L(sys.argv[3]); K=[k for k in A if k in B and (B[k]['t']-A[k]['t']>.2 and B[k]['t']>1.5*A[k]['t'] or B[k]['t']>2)]
K=sorted(K,key=lambda k:A[k]['t']-B[k]['t'])[:40]; print('対象',len(K),flush=True); tot=[0,0]
for k in K:
    R=[[],[]]
    for r in range(5):
        for i in ((0,1) if r%2==0 else (1,0)):
            e={x:y for x,y in os.environ.items() if not x.startswith('ENOMOTO_')}|dict(PYTHONPATH=S+'/'+('py_u38','py_u39')[i],OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS=th)
            o=subprocess.run([sys.executable,'-B',S+'/one_u.py',str(k),th,'20'],env=e,capture_output=True,text=True).stdout
            R[i].append(float([l for l in o.splitlines() if 'RES' in l][0].split()[-1]))
    m=[st.median(x) for x in R]; tot[0]+=m[0]; tot[1]+=m[1]; print(k,'はじめ',A[k]['t'],B[k]['t'],'中央',*m,'最大',max(R[0]),max(R[1]),flush=True)
print('中央の計',*(round(x,2) for x in tot),flush=True)
