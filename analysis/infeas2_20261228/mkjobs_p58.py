# FJSTALL の P58 (analysis/rowsymh_20261210/p58.txt)、種 1、300 秒・直列・交互。1T → 4T。2 時間の上限に合わせて問題を 3 つの組に分ける
import json
P=[l.split()[0] for l in open('../rowsymh_20261210/p58.txt') if l.strip() and not l.startswith('#')]; assert len(P)==58
for th in(1,4):
    V=[(f'pdef_{th}T',{'THREADS':str(th)}),(f'pfs_{th}T',{'THREADS':str(th),'ENOMOTO_MIP_FJSTALL':'1'})]
    J=[[p,1,300,a,e] for i,p in enumerate(P) for a,e in V[::1-2*(i%2)]]
    for c in range(3): json.dump(J[c*40:(c+1)*40],open(f'jobs_p58_{th}T_{c}.json','w')); print(th,c,len(J[c*40:(c+1)*40]))
