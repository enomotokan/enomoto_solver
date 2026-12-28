"""種ごとの良し悪しの表: ○ 良い・× 悪い・= 同じ (秒は 2%、下界は相対 1e-6 以内)。左から種 1・2・3。python3 wl.py [結果.jsonl]"""
import json,os,sys
D={}
for l in open(sys.argv[1] if len(sys.argv)>1 else os.path.dirname(os.path.abspath(__file__))+'/res_r60.jsonl'):
    d=json.loads(l);D[d['p'],d['arm'],d['seed']]=d
def c(x,y):
    a,b=x['status']=='optimal',y['status']=='optimal'
    if a!=b: return '○' if a else '×'
    if a: return '=' if abs(x['time']-y['time'])<=.02*y['time'] else '○' if x['time']<y['time'] else '×'
    return '=' if abs(x['bound']-y['bound'])<=1e-6*abs(y['bound']) else '○' if x['bound']>y['bound'] else '×'
P=['gen-ip054','gen-ip002','mas74','neos5','pk1','mas76','mik-250-20-75-4']
print('| 腕 |'+'|'.join(P)+'|\n|---'*1+'|---'*len(P)+'|')
for a,n in [('noproof','双対証明なし'),('nolit','衝突の節なし'),('nolns','木の大近傍なし'),('nosep','木の分離なし'),('sb0','強分枝なし')]:
    print(f'| {n} |'+'|'.join(''.join(c(D[p,a,s],D[p,'def',s]) for s in '123' if (p,a,s) in D) for p in P)+'|')
