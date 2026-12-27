# k3 の 4T の計測の組: 既定・対照 (種 +10)・k3、300 秒、直列 (k3cnt.txt の数えから)
import json
T='neos-4359986-taipa'; J=[]
def add(p,s):
    for t,d,e in (('qdef',0,{}),('qk3',0,{'ENOMOTO_MIP_OBJUB':'k3'}),('qdefb',10,{})): J.append([p,s+d,300,t+'_4T',dict(e,THREADS='4')])
fast=[T,'fiball','opt1217','b-ball','bienst1','bppc8-02','neos-3116779-oban','supportcase20','neos-4413714-turia']          # 90 秒で解けたもの
slow=['neos-4532248-waihi','bppc8-09','neos-4391920-timok','neos-5178119-nalagi','neos-5193246-nerang','neos-4322846-ryton','ns2071214']
for s in (1,2,3):
    for p in fast: add(p,s)
for p in ('dano3_3','swath2','bienst2'): add(p,1)      # k3 が働かない側の確かめ
for p in ('neos-4532248-waihi',): [add(p,s) for s in (1,2,3)]
for s in (4,5):
    for p in fast[:3]: add(p,s)
for s in (1,2,3):
    for p in slow[1:]: add(p,s)
json.dump(J,open('jobs_k3.json','w')); print(len(J))
