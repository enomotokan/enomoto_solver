import json,math,sys
D={}
for l in open(sys.argv[1]): j=json.loads(l); D.setdefault(j['p'],{})[j['arm']]=j
for n,d in (('n','d'),('cn','c')):
    R=[(D[p][d]['time']+10)/(D[p][n]['time']+10) for p in D if d in D[p] and n in D[p]]
    print(n,d,len(R),'(秒+10) の比',round(math.exp(sum(map(math.log,R))/len(R)),4),'秒の和',round(sum(D[p][n]['time'] for p in D if d in D[p]),1),round(sum(D[p][d]['time'] for p in D if d in D[p]),1),'状態違い',[(p,D[p][n]['status'],D[p][d]['status']) for p in D if d in D[p] and D[p][n]['status']!=D[p][d]['status']],'ノード数違い',[p for p in D if d in D[p] and D[p][n]['nodes']!=D[p][d]['nodes']])
    print('  新しく働いた',[(p,round(D[p][n]['time'],2),round(D[p][d]['time'],2)) for p in D if d in D[p] and D[p][d]['chk'] is not None and D[p][n]['chk'] is None])
