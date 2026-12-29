"""vivcount.jsonl のまとめ: 節があり、強化が対照より多く固定した / 項を落とした問題"""
import json
R=[json.loads(l) for l in open('vivcount.jsonl')]; print('問題',len(R),'誤り',sum('err' in r for r in R),'節あり',sum((r.get('cl') or 0)>0 for r in R))
for r in sorted(R,key=lambda r:-(r.get('cl') or 0)):
    v=r.get('viv'); f=r.get('ref')
    if v and f and (v['drop'] or v['inf']!=f['inf'] or (v['fix'] or 0)!=(f['fix'] or 0)): print(f"{r['p']:32s} bin {r['bin']:7d} 節 {r['cl']:6d} 対照の固定 {f['fix']} 強化 {v['fix']} 落とした項 {v['drop']} 秒 {f['t']}/{v['t']} 止め {f['stop']}{v['stop']}")
