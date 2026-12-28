"""種 2〜6 の (秒+10) の比の幾何平均と 95% 区間 (種で引き直し): python3 ks_ci.py res_ks.jsonl"""
import json,math,random,sys
R={}
for l in open(sys.argv[1]): r=json.loads(l); R[r['problem'],r['seed'],r['tag'].split('_')[0]]=r
gm=lambda x: math.exp(sum(map(math.log,x))/len(x)); t=lambda r: min(r['result'].get('time') or r['wall'],r['tl']); random.seed(1); A=[]
print('| 問題 | 種 2〜6 の秒 (既定 → kql3h) | 比 | 95% 区間 | 遅い種 |\n|---|---|---|---|---|')
for p in dict.fromkeys(k[0] for k in R):
    P=[(t(R[p,s,'jdef']),t(R[p,s,'jkql3h'])) for s in range(2,7)]; q=[(b+10)/(a+10) for a,b in P]; A.append(gm(q))
    B=sorted(gm(random.choices(q,k=5)) for _ in range(10000)); print(f"| {p} | "+' / '.join(f"{a:.1f}→{b:.1f}" for a,b in P)+f" | {gm(q):.3f} | [{B[250]:.3f}, {B[9749]:.3f}] | {sum(x>1 for x in q)}/5 |")
print(f"7 問: {gm(A):.3f}")
