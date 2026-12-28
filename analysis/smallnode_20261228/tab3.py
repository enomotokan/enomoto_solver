import json,sys,collections
S=__import__('os').path.dirname(__import__('os').path.abspath(__file__))+'/res_'
for f in ('r60','r300'):
    D={}
    for l in open(S+f+'.jsonl'):
        d=json.loads(l); D[d['p'],d['arm'],d['seed']]=d
    arms=['def','def2','noproof','nosep','nolns','nolit','sb0']
    for p in dict.fromkeys(k[0] for k in D):
        for a in arms:
            r=[]
            for s in '123':
                d=D.get((p,a,s))
                if d: r.append(f"{d['time']:.1f}s {d['nodes']} b={d['bound']:.6g} o={d['obj'] if d['obj'] is None else round(d['obj'],4)}" if d['status']!='optimal' else f"OPT {d['time']:.1f}s {d['nodes']} o={round(d['obj'],4)}")
            if r: print(f,p,a,' | '.join(r))
