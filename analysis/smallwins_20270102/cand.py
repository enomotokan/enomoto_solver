"""mentions.json から、比 (0.80〜1.20 の 3 桁) と P58・240・規模の語が同じ行か前後 2 行にある所だけを抜き、名前ごとに候補の文を出す。"""
import json,re,collections
M=json.load(open('/tmp/mentions.json')); k=json.load(open('/tmp/k.json'))
use=set(k['切(文字)']+k['切(説明あり)'])
R=re.compile(r'(?<![\d.])(0\.[89]\d\d|1\.[01]\d\d)(?!\d)'); S=re.compile(r'P58|58 問|240 問|解けた|区間|95%|\[0\.\d+, ?[01]\.\d+\]|良い|勝ち|負け')
V=re.compile(r'既定は切|切のまま|既定オフ|オフのまま|閉じ|見送|既定にしな|既定化しな|採らない|線に届|届かな|中立|決まらな|既定にした|既定化|既定に入')
C={}
for a in use:
    o=[]
    for f,ls in M.get(a,{}).items():
        L=open(f,errors='replace').read().split('\n'); T={}
        for i in ls:
            w=' '.join(L[max(0,i-2):i+2])
            if R.search(w) and S.search(w): T[i]=('R',L[i-1].strip()[:420])
            elif V.search(L[i-1]): T[i]=('V',L[i-1].strip()[:300])
        for i,(t,x) in T.items(): o.append((t,f.replace('analysis/',''),i,x))
    if o: C[a]=o
json.dump(C,open('/tmp/cand.json','w'),ensure_ascii=False)
r=[a for a in C if any(x[0]=='R' for x in C[a])]
print(len(use),len(C),len(r),sum(len(x) for v in C.values() for x in v for x in x if isinstance(x,str)))
print(sum(len(x[3]) for a in r for x in C[a] if x[0]=='R'))
