"""README 8 節の本計測の組: 絞り込みのログで札が上限を縮めた (残り < 上限) 問題から 15 問。python3 mkjobs_hard.py"""
import gzip,json,random,re
P=[]
for l in open('res_hard0.jsonl'):
    p=json.loads(l)['problem']
    t=gzip.open(f'../removeC_20261224/logs/hscr_1T_{p}_s1.log.gz','rt',errors='replace').read()
    if any(float(a)<float(b) for a,b in re.findall(r'FJSTALL:.* ([\d.]+) left \(cap ([\d.]+)\)',t)): P.append(p)
P.sort(); print(len(P),*P); random.Random(1).shuffle(P); out=P[15:]; P=sorted(P[:15]); print('外した',*out)
V=[('hdef',{}),('hfs',{'ENOMOTO_MIP_FJSTALL':'1'})]
for t in '14':
    for s in (1,2):
        J=[[p,s,300,f'{a}_{t}T',dict(e,THREADS=t)] for i,p in enumerate(P) for a,e in (V if (i+s)%2 else V[::-1])]
        json.dump(J,open(f'jobs_hard_{t}T_s{s}.json','w')); print(t,s,len(J))
