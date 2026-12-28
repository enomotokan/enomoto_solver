# ENOMOTO_MIP_FJSTALL=1 の計測 (README 6 節): 5 節の 15 問 × 種 1〜3 × 1T・4T × 既定 / 札、120 秒・直列・交互。ryton は 1T・300 秒
import json
P='bnatt500 bnatt400 acc-tight5 no-ip-65059 no-ip-64999 neos-2656603-coxs supportcase29 misc05inf stein45inf neos-2626858-aoos misc04inf neos859080 mod008inf maritime-jg3d9 fhnw-binpack4-18'.split()
V=[('fdef',{}),('ffs',{'ENOMOTO_MIP_FJSTALL':'1'})]; J=[]
for s in (1,2,3):
    for i,p in enumerate(P):
        for t in ('1','4'):
            J+=[[p,s,120,f'{a}_{t}T',dict(e,THREADS=t)] for a,e in (V if (i+s)%2 else V[::-1])]
R=[['neos-4322846-ryton',s,300,f'{a}_1T',dict(e,THREADS='1')] for s in (1,2,3) for a,e in (V if s%2 else V[::-1])]
json.dump(J,open('jobs_fs.json','w')); json.dump(R,open('jobs_fsr.json','w')); print(len(J),len(R))
