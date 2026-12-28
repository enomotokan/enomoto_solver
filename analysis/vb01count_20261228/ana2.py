import json
S='/tmp/claude-0/s/791432708103/scratchpad/vb/'
for th in '14':
    R={}
    for l in open(S+f't{th}.jsonl'): d=json.loads(l); R[d['name']]=d
    for l in open(S+f'm{th}.jsonl'): d=json.loads(l); R[d['name']]=d
    multi=set(open(S+f'multi{th}').read().split())
    tk=lambda r:sum(s[4] for s in r['sub'])/1e9
    V=[(r,[x for x in r['runs'] if x['used'] and not x.get('comp')]) for r in R.values()]; V=[(r,u) for r,u in V if u]
    F=[(r,u[0]) for r,u in V]; H=[(r,x) for r,x in F if x['z'] is not None]; N=[(r,x) for r,x in F if x['z'] is None]
    same=lambda r,x:r['start'] is not None and abs(r['start']-x['z'])<=1e-6*max(1,abs(x['z']))
    sec=lambda L:sum(x['secs'] or 0 for _,x in L)
    print(f"== {th}T: {len(R)} 問、回った {len(V)}、解あり {len(H)} (うち開始解と同じ値 {sum(same(r,x) for r,x in H)}、固定 {sum(x['changed']>0 for _,x in H)}、証明 {sum(x['opt'] for _,x in H)})、解なし {len(N)}")
    print(f"   秒 解あり {sec(H):.1f} 解なし {sec(N):.1f}; 1 秒以上の問題 {sum((x['secs'] or 0)>=1 for _,x in F)}、0.1 秒未満 {sum((x['secs'] or 0)<.1 for _,x in F)}; 固定・証明ありの秒 {sec([(r,x) for r,x in H if x['changed'] or x['opt']]):.2f}")
    print('   開始解と同じ:',[(r['name'],x['secs']) for r,x in H if same(r,x)])
    print('   固定・証明:',[(r['name'],x['changed'],x['opt'],x['secs']) for r,x in H if x['changed'] or x['opt']])
    print('   重い:',[(r['name'],x['secs'],round(tk(x),1),x['z'],r['start'],round(r['secs'],1)) for r,x in sorted(F,key=lambda t:-(t[1]['secs'] or 0)) if (x['secs'] or 0)>=1])
    n=i0=g=0
    for r,u in V:
        for a,b in zip(u,u[1:]):
            n+=1; sf=[f[:4] for f in a['fix']]==[f[:4] for f in b['fix']]; st=[(s[0],s[2],s[3],s[4]) for s in a['sub']]==[(s[0],s[2],s[3],s[4]) for s in b['sub']]
            print(f"     2回目以後 {r['name']:24s} 前 {a['z']} 今 {b['z']} 固定 {b['changed']} 秒 {a['secs']}→{b['secs']} 固定数同じ {sf} サブ同じ {st} サブ本数 {len(a['sub'])}/{len(b['sub'])}")
