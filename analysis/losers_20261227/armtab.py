# arms.jsonl の表: 腕ごとにノード数と秒 (種 1〜5)、(ノード+100)・(秒+1) の幾何平均、当方は根の下界
import json,math
R={}
for l in open('arms.jsonl'): r=json.loads(l);R[r['a'],r['s']]=r
A=[]
for a,_ in R:
    if a not in A: A.append(a)
print('| 腕 | ノード 種 1〜5 | 秒 種 1〜5 | ノードの幾何平均 | 秒の幾何平均 | 根の下界 (種 1〜5) |\n|---|---|---|---|---|---|')
for a in A:
    if 'H' in a: continue  # HiGHS の根の固定が渡した最適解を切るので、読めない
    q=[R.get((a,s)) for s in range(1,6)];z=[x for x in q if x]
    g=lambda k,c:math.exp(sum(math.log((x[k] or 0)+c) for x in z)/len(z))-c
    rt=lambda x:'—' if not x or not x.get('root') else (f"{float(x['root'][0]):.2f}" if isinstance(x['root'],list) else x['root'][:5])
    print('|',a,'|',' / '.join('—' if not x else str(x.get('nd'))+('' if x['st'].lower()=='optimal' else '*') for x in q),'|',' / '.join('—' if not x else f"{x['t']:.1f}" for x in q),'|',round(g('nd',100)),'|',f"{g('t',1):.1f}",'|',' / '.join(rt(x) for x in q),'|')
