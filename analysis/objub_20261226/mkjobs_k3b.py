# k3 が遅く見えた 3 問の確かめ: 新しい種 4〜6、既定・x・k3・対照 (種 +10)、4T・300 秒・直列。種 1〜3 とは混ぜずに読む
import json
J=[]
for s in (4,5,6):
    for p in ('bppc8-09','neos-4391920-timok','neos-4413714-turia'):
        for t,d,e in (('qdef',0,{}),('qk3',0,{'ENOMOTO_MIP_OBJUB':'k3'}),('qx',0,{'ENOMOTO_MIP_OBJUB':'x'}),('qdefb',10,{})): J.append([p,s+d,300,t+'_4T',dict(e,THREADS='4')])
json.dump(J,open('jobs_k3b.json','w')); print(len(J))
