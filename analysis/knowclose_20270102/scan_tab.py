import json,collections,re
W='/home/user/enomoto_solver/analysis/'
names=set(json.load(open(W+'rel240g_20261228/problems.json'))['all'])|set(json.load(open(W+'lcggain_20261208/p58.json')))
N=sorted(names,key=len,reverse=True)
R=[json.loads(l) for l in open('scan.jsonl')]; A=collections.defaultdict(list); B=collections.Counter(); seen=collections.Counter()
for r in R:
    b=r['f'].split('/')[-1]; p=next((n for n in N if n in b),'?'+b[:25]); seen[p]+=1
    if r['cl'][-1] is None: continue
    B[p]+=1; x=r['res'] or {}; e=x.get('time') or r['end'] or 0; d=e-r['cl'][-1]
    if d>max(5,.15*e): A[p].append((round(d,1),round(r['cl'][-1],1),round(e,1)))
print('ログのある問題',len(seen),'(240+P58 のうち',len(names&set(seen)),') 閉じた問題',len(B),'長い問題',len(A))
for p,v in sorted(A.items(),key=lambda t:-max(t[1])[0]): print(p,'閉',B[p],'長',len(v),'最大',max(v),'中央',sorted(v)[len(v)//2])
