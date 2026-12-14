import re,glob,json,collections,sys
src=open('src/mip/solver.rs').read().split('\n')
body=src[1204:2790]
fields=[];cur_doc=[]
for i,l in enumerate(body):
    s=l.strip()
    if s.startswith('//'):
        cur_doc.append(s.lstrip('/ ')); continue
    m=re.match(r'    (?:pub\([\w:]+\)\s+|pub\s+)?(\w+)\s*:\s*(.+?)\s*$',l)
    if m and not l.startswith('        '):
        fields.append((m.group(1),m.group(2).rstrip(','),1205+i,' '.join(cur_doc)[:400]))
    if s and not s.startswith('#'): cur_doc=[]
names={f[0] for f in fields}
cnt=collections.defaultdict(collections.Counter)
pat=re.compile(r'\b(?:self|s|solver|sv|me|this|sub|w)\s*\.\s*(\w+)\b')
for f in glob.glob('src/**/*.rs',recursive=True):
    t=open(f).read()
    for m in pat.findall(t):
        if m in names: cnt[m][f.replace('src/mip/','').replace('src/','')]+=1
res=[dict(name=n,ty=ty,line=ln,doc=d,cnt=dict(cnt[n])) for n,ty,ln,d in fields]
json.dump(res,open(sys.argv[1],'w'),ensure_ascii=False,indent=0)
print(len(res))
