"""束を半分に割った比べの作業表 (README §5.2)。束で道筋 (ノード数か状態) が変わり、切か入のどちらかで解けた (問題, 種) だけ。
切・probe,gap1・objr,sub の 3 腕を続けて回し、腕の順は回ごとにずらす。"""
import json
R={}
for r in map(json.loads,open('res_p58.jsonl')): R[r['problem'],r['seed'],r['tag']]=r['result']
A=[('half_def',{}),('half_pg',{'ENOMOTO_MIP_OUTCOME_PRE':'probe,gap1'}),('half_os',{'ENOMOTO_MIP_OUTCOME_PRE':'objr,sub'})]
j,n,t=[],0,0
for p,s in dict.fromkeys(k[:2] for k in R):
    a,b=R[p,s,'p58_def'],R[p,s,'p58_all']
    if (a['nodes'],a['status'])==(b['nodes'],b['status']) or 'optimal' not in (a['status'],b['status']): continue
    k=n%3; j+=[[p,'ours',s,120,g,e] for g,e in A[k:]+A[:k]]; n+=1; t+=1.5*(a['time']+b['time'])
json.dump(j,open('jobs_half.json','w')); print(n,'組',len(j),'回 見込み',round(t/60),'分')
