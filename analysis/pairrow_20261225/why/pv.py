"""腕ごとの秒と、切に対する比 (秒+10 の幾何平均): pv.py <jsonl> <スレッド> <秒の上限>"""
import json,math,sys
R={}
for r in map(json.loads,open(sys.argv[1])):
    if r['threads']==sys.argv[2]: R.setdefault(r['problem'],{}).setdefault(r['arm'],{})[r['seed']]=(r['time'] if r['status'] in('optimal','infeasible') else float(sys.argv[3]),r['status']=='optimal')
A=['0','eclp','ex','1']; print('| 問題 |',' | '.join(A),'|')
for p,d in R.items():
    c=[]
    for a in A:
        if a not in d: c.append('-'); continue
        k=sorted(set(d[a])&set(d['0'])); g=math.exp(sum(math.log((d[a][s][0]+10)/(d['0'][s][0]+10)) for s in k)/len(k))
        c.append(f"{sum(d[a][s][1] for s in k)}/{len(k)} {g:.3f} ("+' '.join(f'{d[a][s][0]:.0f}' for s in k)+')')
    print('|',p,'|',' | '.join(c),'|')
