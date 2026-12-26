# creep150.py・creep_real.py の出力をまとめる: python3 agg_creep.py <jsonl...>
import json,math,sys
for f in sys.argv[1:]:
    R={}
    for l in open(f):
        r=json.loads(l); R.setdefault((r.get('p',r['s']),r['th'],r['s']),{})[r['a']]=r
    P={k:v for k,v in R.items() if len(v)==2}; print(f.split('/')[-1],'組',len(P))
    for th in sorted({k[1] for k in P}):
        V=[v for k,v in P.items() if k[1]==th]; q=lambda v,a:v[a]['t'] or 0
        print(' ',th+'T','答え違い',[k for k,v in P.items() if k[1]==th and v['0']['st']!=v['1']['st']],'秒計',*[round(sum(q(v,a) for v in V),1) for a in '01'],'比',round(math.exp(sum(math.log((q(v,'1')+10)/(q(v,'0')+10)) for v in V)/len(V)),3),'最大MB',*[max(v[a]['mb'] for v in V) for a in '01'],{L:[sum(v[a]['mb']>L for v in V) for a in '01'] for L in (300,500,1000)})
    if 'real' in f:
        for k,v in P.items(): print(k[0],k[1]+'T 種'+str(k[2]),*[f"[{v[a]['st']} {v[a]['t'] and round(v[a]['t'],1)} n={v[a]['n']} {v[a]['obj']} {v[a]['mb']}MB]" for a in '01'],v['1']['fire'],'道筋同じ' if (v['0'].get('same_path') or v['1'].get('same_path')) else '道筋違い',v['0'].get('lines') or v['1'].get('lines'))
    else:
        for k,v in P.items():
            if v['1']['mb']>300 or v['1']['mb']>v['0']['mb']+60 or v['1']['t']>v['0']['t']+2: print('  ',k[0],v['0'],v['1'])
