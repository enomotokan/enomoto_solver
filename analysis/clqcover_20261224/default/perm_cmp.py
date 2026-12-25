"""並びを混ぜた neos-960392 (種 1) で既定と =0 を比べる。python3 perm_cmp.py res.jsonl"""
import json,math,random,sys
R={}
for l in open(sys.argv[1]):
    r=json.loads(l); d=next(v for v in r.values() if isinstance(v,dict) and 'bound' in v); R[r['tag'],r['problem']]=d
K=[p for t,p in R if t=='n_def' and ('n_off',p) in R]
for t in('n_def','n_off'):
    v=[R[t,p] for p in K]; print(t,len(v),'0 ノード',sum(x['nodes']==0 for x in v),'平均秒',round(sum(x['time'] for x in v)/len(v),2),{(x['status'],x['objective']) for x in v})
random.seed(0); x=[math.log((R['n_def',p]['time']+1)/(R['n_off',p]['time']+1)) for p in K]; g=lambda v:math.exp(sum(v)/len(v)); b=sorted(g(random.choices(x,k=len(x))) for _ in range(4000)); print(len(x),'比 (ずらし 1 秒)',round(g(x),3),[round(b[100],3),round(b[3900],3)])
print([(round(R['n_def',p]['time'],1),round(R['n_off',p]['time'],1)) for p in K])
