"""FJSTALL の表と、閉じる線 1・2 の計算 (README 6 節): python3 tab_fs.py res_fs.jsonl ... (秒+10、種の幾何平均 → 問題の幾何平均、区間は問題で引き直し)"""
import json,math,random,sys
R={}
for f in sys.argv[1:]:
    for l in open(f): r=json.loads(l); R[r['problem'],r['seed'],{'pdef':'fdef','pfs':'ffs'}.get(k:=r['tag'].split('_')[0],k),r['threads']]=r
gm=lambda x: math.exp(sum(map(math.log,x))/len(x))
t=lambda r: min(r['result'].get('time') or r['wall'],r['tl'])
random.seed(1)
bad={}
for th in(1,4):
    G={}
    print(f"\n{th}T\n| 問題 | 秒 (既定 → 札、種ごと) | (秒+10) の比 | ノードの組が同じ | 終わり |\n|---|---|---|---|---|")
    for p in dict.fromkeys(k[0] for k in R):
        S=[s for s in range(1,20) if (p,s,'fdef',th) in R and (p,s,'ffs',th) in R]
        if not S: continue
        P=[(R[p,s,'fdef',th],R[p,s,'ffs',th]) for s in S]; G[p]=gm([(t(b)+10)/(t(a)+10) for a,b in P])
        same=sum(a['result'].get('nodes')==b['result'].get('nodes') for a,b in P)
        st=' '.join(a['result']['status'][:5]+('' if a['result']['status']==b['result']['status'] else '→'+b['result']['status'][:5]) for a,b in P)
        print(f"| {p} | "+' / '.join(f"{t(a):.1f}→{t(b):.1f}" for a,b in P)+f" | {G[p]:.3f} | {same}/{len(S)} | {st} |")
        for q in P:
            for r in q:
                x=r['result']
                if x['status'] in('optimal','infeasible'): bad.setdefault(p,set()).add('inf' if x['status']=='infeasible' else round(x['objective'],5))
    v=list(G.values())
    if v:
        B=sorted(gm(random.choices(v,k=len(v))) for _ in range(10000)); print(f"全体 {len(v)} 問: {gm(v):.3f} [{B[250]:.3f}, {B[9749]:.3f}]")
print('食い違い',{p:v for p,v in bad.items() if len(v)>1} or 'なし')
