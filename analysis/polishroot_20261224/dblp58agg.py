import json,math
D={(r['problem'],r['seed'],r['tag']):r['result'] for r in map(json.loads,open('res_dblp58cmp.jsonl'))}
gm=lambda v:math.exp(sum(v)/len(v))
P={}
for p,s in dict.fromkeys(k[:2] for k in D):
    q=[math.log((D[p,s,'p58ds'+x]['time']+1)/(D[p,s,'p58defs'+x]['time']+1)) for x in('','2')]
    print(p,s,[round(math.exp(x),3) for x in q]); 
    if p!='neos-860300': P.setdefault(p,[]).append(sum(q)/2)
print('8組',gm([x for v in P.values() for x in v]),{p:round(gm(v),3) for p,v in P.items()})
print('58問',math.exp(sum(sum(v)/3 for v in P.values())/58))
