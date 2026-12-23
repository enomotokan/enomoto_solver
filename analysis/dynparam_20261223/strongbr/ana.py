import json,math,collections,sys
F=sys.argv[1]
R=[json.loads(l) for l in open(F)]
arms=['def','lah','lad','pl0','sbs']
for th in (1,4):
  g=collections.defaultdict(dict)
  for r in R:
    if r['threads']==th: g[(r['problem'],r['seed'])][r['arm']]=r['result']
  P=sorted({p for p,s in g}); tot={a:[] for a in arms}
  print(f'== {th}T')
  for p in P:
    row=[math.exp(sum(math.log(g[(p,s)][a]['time']+1) for s in (1,2))/2) for a in arms]
    for a,v in zip(arms,row): tot[a].append(math.log(v)-math.log(row[0]))
    print(f'{p:18s}', ' '.join(f'{a}:{v:6.1f}' for a,v in zip(arms,row)), ' best', arms[min(range(5),key=lambda i:row[i])])
  print('sgm vs def', {a:round(math.exp(sum(v)/len(v)),3) for a,v in tot.items()})
  print('not optimal', [(k,a,x['status']) for k,v in g.items() for a,x in v.items() if x['status']!='optimal'])
  print('obj mismatch', [k for k,v in g.items() if len({round(x.get('objective') or 0,4) for x in v.values()})>1])
