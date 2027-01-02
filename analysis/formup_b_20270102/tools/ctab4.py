"""count4.jsonl のまとめ: python3 ctab4.py [count4.jsonl]"""
import json,sys
R=[json.loads(l) for l in open(sys.argv[1] if len(sys.argv)>1 else 'count4.jsonl')]; opt={r['p']:r['opt'] for r in R if 'opt' in r}
for F in ('raw','pre'):
    Q=[r for r in R if r['form']==F]; ok=[r for r in Q if 'err' not in r]; L=[r for r in ok if r.get('rows')]; d=sorted(r['det'] for r in ok); up=[]; imp=[]
    for r in L:
        o=opt.get(r['p'])
        if r.get('st1')=='Optimal' and abs(r['lp1']-r['lp0'])>1e-6*max(1,abs(r['lp0'])): up.append((100*(r['lp1']-r['lp0'])/(o-r['lp0']) if o is not None and o!=r['lp0'] else None,r))
    print(f"== {F}: 問題 {len(Q)} 失敗 {[(r['p'],r['err'][-60:]) for r in Q if 'err' in r]}"); print('式が出た',len(L),'| 束ねた行あり',sum(r['merge']>0 for r in L),'| 強めた行あり',sum(r['tight']>0 for r in L),'| 新しい向きあり',sum(r['new']>0 for r in L),'| 外せる行あり',sum(r['drop']>0 for r in L),'| 差し引き行が減る',sum(r['drop']>r['rows'] for r in L),'| 公開解で破れ',[(r['p'],r['bad'],r['worst']) for r in L if r.get('bad')],'| 検出 中央',d[len(d)//2],'最大',d[-1],'打ち切り',sum(r['cut'] for r in ok))
    print('LP が終わらない',[r['p'] for r in L if r.get('st1')!='Optimal'])
    for g,r in sorted(up,key=lambda x:-(x[0] or 0)): print(f"{r['p']:32s} 閉じ {g if g is None else round(g,2)}% LP {r['lp0']:.6g}→{r['lp1']:.6g} (置換 {r.get('lp2')}) 式 {r['rows']} 束ね {r['merge']} 強め {r['tight']} 新 {r['new']} 外す {r['drop']}/{r['m']} 検出 {r['det']}")
    print('行が 5% 以上減る',[(r['p'],r['m'],r['rows']-r['drop']) for r in L if r['drop']-r['rows']>=.05*r['m']])
