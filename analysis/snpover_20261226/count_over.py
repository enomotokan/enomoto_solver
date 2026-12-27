"""過去の記録で、求解の時間 (result.time) が上限を 5% 以上かつ 1 秒以上超えた回を問題ごとに数える。python3 count_over.py [この日付以降=20261203]
上限のわかる行 (tl) だけ、上限 10 秒以上、ENOMOTO の回だけ (cfg・solver などに highs・scip・copt の入る行は除く)。"""
import glob, json, collections, re, sys
since=int(sys.argv[1]) if len(sys.argv)>1 else 20261203
N=collections.Counter(); O=collections.defaultdict(list); runs=0; files=set(); probs=set(); seen=set()
for f in glob.glob('../**/*.jsonl', recursive=True):
    m=re.search(r'_(20\d{6})',f)
    if not m or int(m[1])<since: continue
    for l in open(f, errors='replace'):
        try: d=json.loads(l)
        except Exception: continue
        if not isinstance(d,dict): continue
        r=d.get('result') if isinstance(d.get('result'),dict) else d
        t,tl=r.get('time'),d.get('tl') or d.get('limit') or d.get('time_limit'); p=d.get('problem') or d.get('name')
        try: t,tl=float(t),float(tl)
        except Exception: continue
        lab=' '.join(str(d.get(k,'')) for k in('cfg','solver','tag','arm','who','kind')).lower()
        if tl<10 or any(s in lab for s in('highs','scip','copt','gurobi')): continue
        key=(p,t,r.get('nodes'))
        if key in seen: continue
        seen.add(key); runs+=1; probs.add(p); files.add(f)
        th=str(d.get('threads',d.get('th','?')))
        if t>1.05*tl and t>tl+1: O[p].append((round(t-tl,1),tl,th,lab.strip()[:24],f[3:]))
print(f'{since} 以降: 回 {runs}・問題 {len(probs)}・ファイル {len(files)}。5% 以上かつ 1 秒以上の超過: 回 {sum(map(len,O.values()))}・問題 {len(O)}')
for p,v in sorted(O.items(),key=lambda kv:-max(kv[1])[0]):
    v.sort(reverse=True); print(f'{p}: {len(v)} 回、大きい順', '; '.join(f'+{a} (上限 {b:g}, {c}T, {l}, {f})' for a,b,c,l,f in v[:2]))
