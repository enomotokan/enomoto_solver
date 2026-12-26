"""3 腕の表: python3 tab3.py res.jsonl [札,札,…]"""
import json,collections,sys,math
R=collections.defaultdict(dict); T=(sys.argv[2] if len(sys.argv)>2 else 'def,hc,e').split(',')
for l in open(sys.argv[1]):
    d=json.loads(l); r=d['result']; R[d['problem'],d['threads'],d['seed']][d['tag']]=(r['status'][:4],round(r.get('time') or -1,1),r.get('nodes'),r.get('objective'),r.get('bound'))
for k in sorted(R,key=str): print(*k,{t:R[k][t] for t in T if t in R[k]})
G=collections.defaultdict(list)
for k,v in R.items():
    for t in T[1:]:
        if t in v and T[0] in v: G[k[0],k[1],t].append(math.log((v[t][1]+1)/(v[T[0]][1]+1)))
for k,v in sorted(G.items()): print('比',*k,round(math.exp(sum(v)/len(v)),3),len(v))
