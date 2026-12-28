"""TKSCAN=2 の走 (run.py の scan) の集計: 木とサブ MIP の CPU 秒 ÷ 手間の秒を TICKFILL の文字ごとに、既定のサブ MIP は段ごとにも。
python3 scan.py <結果.jsonl>.log/"""
import json,glob,re,sys,os
P=['gen-ip054','gen-ip002','pk1','mas76','mas74','mik-250-20-75-4','neos5'];A=sys.argv[2].split(',') if len(sys.argv)>2 else ['csd','csdf','csdh','csdl','csdp','csdfhlp']
def load(p,a):
    for f in glob.glob(sys.argv[1]+f'/{p}.*'):
        m=re.search(r'TICKFILL=(\w+)\.s1',f)
        if (m[1] if m else 'csd')==a:
            for l in open(f):
                if l.startswith('TKSCAN {'): return json.loads(l[7:])
def agg(d,sub):
    v=[x for k,x in d.items() if k.startswith('s:')==sub]
    return sum(x[1] for x in v),sum(x[2] for x in v)
for sub in (True,False):
    print('\n'+('サブ MIP' if sub else '外側'),'CPU 秒 (手間に対する比)\n| 問題 | '+' | '.join(A)+' |\n|'+'---|'*(len(A)+1))
    for p in P:
        r=[]
        for a in A:
            d=load(p,a); c,t=agg(d,sub) if d else (0,1); r.append(f'{c:.1f} ({c/max(t,1e-9):.2f})')
        print(f'| {p} | '+' | '.join(r)+' |')
for a in (A[0],A[-1]):
    print('\nサブ MIP の段ごと',a,': 段 回数 CPU 秒/手間の秒')
    for p in P:
        d=load(p,a); print(p,'; '.join(f'{k[2:]} {x[0]:.0f} {x[1]:.2f}/{x[2]:.2f}' for k,x in sorted(d.items(),key=lambda z:-(z[1][1]-z[1][2])) if k.startswith('s:') and x[1]>.02))
