import json,sys,os,subprocess,statistics as st,random
S='/tmp/claude-0/s/531903760888/scratchpad'
A,B=[{d['s']:d for d in map(json.loads,open(f'{S}/uf/n1_{a}.jsonl'))} for a in('r038','r039')]
d=lambda k:B[k]['t']-A[k]['t']
slow=[k for k in A if d(k)>.2 and B[k]['t']>1.5*A[k]['t']]; slow=sorted(slow,key=lambda k:-d(k))[:10]
both=[k for k in A if max(A[k]['t'],B[k]['t'])>2]; random.seed(1); both=random.sample(both,14)   # 結果の差で選ばない組
for nm,K in(('候補が遅く見えた種',slow),('2 秒越えから無作為',both)):
    T=[[],[]]
    for k in K:
        R=[[],[]]
        for r in range(4):
            for i in ((0,1) if r%2==0 else (1,0)):
                e={x:y for x,y in os.environ.items() if not x.startswith('ENOMOTO_')}|dict(PYTHONPATH=S+'/'+('py_u38','py_u39')[i],OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS='1')
                o=subprocess.run([sys.executable,'-B','-c',f"import sys,time;sys.path.insert(0,'/home/user/enomoto_solver/analysis/userfuzz_20261228')\nimport run;from gen import gen;run.TL=None;g=gen({k});t=time.time();run.ours(g,1);print(time.time()-t)"],env=e,capture_output=True,text=True).stdout
                R[i].append(float(o.split()[-1]))
        for i in(0,1): T[i].append(st.mean(R[i]))
        print(k,'はじめ',A[k]['t'],B[k]['t'],'平均',*(round(st.mean(x),2) for x in R),'幅',*(f'{min(x):.2f}-{max(x):.2f}' for x in R),flush=True)
    print(nm,'平均の計',round(sum(T[0]),1),round(sum(T[1]),1),'候補が遅い種',sum(b>a for a,b in zip(*T)),'/',len(K),flush=True)
