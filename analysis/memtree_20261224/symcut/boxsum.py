"""boxchk.py の集計。検出力あり = 広げた数 1 以上で、札なしの問題に打ち切り値より良い解がある"""
import json,sys,glob,collections
for pre in sys.argv[1:]:
    R=[json.loads(l) for f in sorted(glob.glob(pre+'*.jsonl')) for l in open(f)]; c=collections.Counter(); bad=[]; crossbad=[]
    for r in R:
        c['問']+=1
        if 'B' not in r or 'A' not in r: continue
        c['再スタート']+=1; cut=float(r['B_log'][1]); same=r['A_log']==r['B_log']; c['途中が同じ']+=same
        w=r.get('w') or [0,0,0,0]; good=r['B'][0]=='Optimal' and r['B'][1]<cut-1e-6
        c['F が空でない']+=good
        if w[0] or w[3]: c['広げた・越えた']+=1
        if (w[0] or w[3]) and good:
            c['検出力あり']+=1; c['うち固定']+=w[1]
            if not(r['A'][0]=='Optimal' and abs(r['A'][1]-r['B'][1])<1e-6): bad.append((r['name'],r['A'],r['B'],cut,w,same))
            if w[3]: crossbad.append((r['name'],w))
        if r['B'][0] not in('Optimal','Infeasible') or r['A'][0] not in('Optimal','Infeasible'): c['HiGHS 時間切れ']+=1
    print(pre.split('/')[-1],dict(c)); print('  最適解が消えた',bad[:20],'F が空でないのに越え',crossbad[:10])
