"""過去の記録 (analysis/**/*.jsonl) の行の形を調べる"""
import glob, json, collections
C=collections.Counter(); ex={}
for f in glob.glob('../**/*.jsonl*', recursive=True):
    if f.endswith('.gz'): continue
    try:
        for i,l in enumerate(open(f, errors='replace')):
            if i>2: break
            d=json.loads(l)
            if isinstance(d,dict):
                k=tuple(sorted(x for x in d if any(s in x.lower() for s in('time','sec','limit','tl','wall','thread'))or x in('T','th','t','problem','name','inst'))); C[k]+=1; ex.setdefault(k,(f,l[:260]))
    except Exception: pass
for k,n in C.most_common(28): print(n,k,ex[k])
