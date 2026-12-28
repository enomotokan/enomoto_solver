"""既存の 1T の結果 (2026-12-10 以後、札は問わない) から、最初の解が 30 秒より後か出なかった問題を数える (README 8 節)。リポジトリの根で動かす"""
import json,glob,collections
D=collections.defaultdict(list)
for f in glob.glob('analysis/*/**/*.jsonl',recursive=True):
    if not f.split('/')[1][-8:].isdigit() or f.split('/')[1][-8:]<'20261210': continue
    for l in open(f,errors='replace'):
        try:r=json.loads(l)
        except: continue
        x=r.get('result') if isinstance(r,dict) else None
        if not isinstance(x,dict) or 'first_solution_time' not in x or r.get('threads',1)!=1 or 'problem' not in r: continue
        D[r['problem']].append((x['first_solution_time'],x['status'],r.get('tl'),f.split('/')[1]))
C={}
for p,v in D.items():
    if any(a[1]=='infeasible' for a in v): continue
    late=[a for a in v if (a[0] is None and a[1]!='optimal' and (a[2] or 0)>=60) or (a[0] or 0)>30]
    if late: C[p]=(len(late),len(v),collections.Counter('無' if a[0] is None else '遅' for a in late),max(a[3][-8:] for a in late),max(a[2] or 0 for a in v))
if __name__=='__main__':
    print(sum(map(len,D.values())),len(D),len(C))
    for p,c in sorted(C.items()): print(p,c[0],'/',c[1],dict(c[2]),c[3],c[4])
