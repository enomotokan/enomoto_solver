"""既定が切の環境変数ごとに、記録 (analysis の md・docs) で触れた所を集める → mentions.json {名前: {ファイル: [行番号…]}}。
短い名前 (ENOMOTO_MIP_ を除いた形) でも、6 文字以上か _ を含むものは拾う。"""
import json,re,glob,collections
D=json.load(open('analysis/smallwins_20270102/env_all.json'))
names=[a for a,v in D.items() if not any(x['kind']=='env_def' and x['default'].strip('"') not in('0','off') for x in v)]
sh={}
for a in names:
    sh[a]=a
    s=re.sub(r'^ENOMOTO_(MIP_|T_)?','',a)
    if len(s)>=5 or '_' in s: sh.setdefault(s,a)
M=collections.defaultdict(lambda: collections.defaultdict(list))
files=[f for f in glob.glob('analysis/**/*.md',recursive=True)+glob.glob('docs/*.md')+glob.glob('research_notes/**/*.md',recursive=True) if 'smallwins' not in f]
tok=re.compile(r'[A-Z][A-Z0-9_]{3,}')
for f in files:
    for i,l in enumerate(open(f,errors='replace'),1):
        for t in set(tok.findall(l)):
            t=t.strip('_')
            if t in sh: M[sh[t]][f].append(i)
json.dump(M,open('/tmp/mentions.json','w'),ensure_ascii=False)
print(len(files),len(names),len(M))
