"""tunable!(名前, 既定, 型) を全部拾い、同じ名前で違う既定、または定数でない既定を一覧にする"""
import re,sys,glob,collections
d=collections.defaultdict(list)
for f in glob.glob(sys.argv[1]+'/src/**/*.rs',recursive=True):
    s=open(f).read()
    for m in re.finditer(r'tunable!\(\s*"([A-Z0-9_a-z]+)"\s*,',s):
        i=m.end(); dep=0; j=i; q=False
        while True:
            c=s[j]
            if c in '([{': dep+=1
            elif c in ')]}': dep-=1
            if dep<0 or (c==',' and dep==0): break
            j+=1
        d[m[1]].append((re.sub(r'\s+',' ',s[i:j].strip()),f.split('/src/')[1],s.count('\n',0,m.start())+1))
const=lambda e: re.fullmatch(r'-?[\d._]+(e-?\d+)?(_?[fui]\w+)?|"[^"]*"|true|false|f64::INFINITY|(usize|u64|u32|i64)::MAX|([\w]+::)*[A-Z][A-Z0-9_]*',e) is not None
print('名前',len(d),'箇所',sum(map(len,d.values())))
print('## 同じ名前で違う既定')
for n,v in sorted(d.items()):
    if len({e for e,_,_ in v})>1: print(n,v)
print('## 既定が定数でない')
for n,v in sorted(d.items()):
    for e,f,l in v:
        if not const(e): print(n,'|',e,'|',f'{f}:{l}')
