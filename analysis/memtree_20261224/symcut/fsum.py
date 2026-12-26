"""fchk.py の集計"""
import json,sys,glob,collections
for pre in sys.argv[1:]:
    R=[json.loads(l) for f in glob.glob(pre+'*.jsonl') for l in open(f)]; c=collections.Counter(); b=[]
    for r in R:
        c['問']+=1; c['panic']+=r['panic']
        for s in r['st']:
            w='木' if s['nodes']>1 else '根'
            c[w+' 再スタート']+=1
            if s['gens'] and s['F'] and (s['tight'] or s['rows']>0): c[w+' 検出力あり']+=1; c[w+' 解']+=s['F']; c[w+' 締め']+=s['tight'] or 0; c[w+' 足した行']+=max(s['rows'],0)
            if s['bad']: b.append((r['name'],s))
        for _,a,k,o in r['cut']: c['SYMCUT 確かめ']+=1; c['効いた']+=int(k)>int(a)
        for _,x,g,cr in r['w']: c['広げた']+=int(x)>0; c['越え']+=int(cr)>0
        for o in r['of']: c['軌道固定で刈った']+=int(o[3]); c['軌道固定の締め']+=int(o[1])
    print(pre.split('/')[-1],dict(c)); print('  解が消えた',len(b),b[:6])
