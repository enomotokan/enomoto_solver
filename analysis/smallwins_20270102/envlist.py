"""src の環境変数を全部抜き出す: 名前、読み方 (env_str・env_def・tunable・env::var)、既定の値、場所、直前と直後の説明文。"""
import re,glob,json,collections
D=collections.OrderedDict()
pat=re.compile(r'(env_str|env_def|tunable)!\(\s*"([A-Z0-9_]+)"\s*(?:,\s*((?:[^()]|\([^()]*\))*?))?\)|env::var(?:_os)?\(\s*"([A-Z0-9_]+)"\s*\)')
for f in sorted(glob.glob('src/**/*.rs',recursive=True)):
    s=open(f).read(); L=s.split('\n')
    for m in pat.finditer(s):
        ln=s.count('\n',0,m.start())+1
        kind=m.group(1) or 'var'; name=m.group(2) or m.group(4)
        # 直前の説明文: 関数の doc コメントまで遡る (30 行まで)
        c=[];i=ln-2
        while i>=0 and ln-i<30:
            t=L[i].strip()
            if t.startswith('//'): c.append(t.lstrip('/ '))
            elif c: break
            i-=1
        D.setdefault(name,[]).append(dict(kind=kind,default=(m.group(3) or '').strip()[:60],at=f'{f}:{ln}',line=L[ln-1].strip()[:200],doc=' '.join(reversed(c))[:600]))
json.dump(D,open('analysis/smallwins_20270102/env_all.json','w'),ensure_ascii=False,indent=0)
k=collections.Counter()
for n,v in D.items(): k['+'.join(sorted({x['kind'] for x in v}))]+=1
print(len(D),k)
