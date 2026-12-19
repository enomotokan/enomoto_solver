# 前処理の段ごとの秒の集計: cd <ログの置き場> && python3 summ.py  (ログは analysis/polishtime_20261210/one.sh で ENOMOTO_MIP_DEBUG_PRETIME を付けて取ったもの。コミットしない)
import re,glob,json,sys
pats=[('fold',r'MIP_FOLD: no fold .*? in ([\d.]+)s'),('symfront',r'PRELCG summary: .*front_secs ([\d.]+)'),('lpprobe',r'LP probing: the first LP stopped: \w+ \(([\d.]+)s'),
('probe',r'MIP: probing: \d+ of \d+ binaries probed .*?\(([\d.]+)s'),('enum',r'enumeration presolve \(after probing\).*\(([\d.]+)s\)'),('equiv',r'equivalence pass with implications: .*\(([\d.]+)s\)'),
('clqext',r'clique extension: .*, ([\d.]+)s\)'),('sym',r'symmetry: (?:\d+ generators|none).*?\(([\d.]+)s'),('prelcg',r'PRELCG summary: secs ([\d.]+)')]
for f in sorted(glob.glob('*.log')):
    L=open(f).read().splitlines()
    if not L: print(f,'空'); continue
    first=float(L[0].split()[0])
    pt=[l for l in L if 'PRETIME total' in l]
    pre=float(pt[0].split()[0]) if pt else float('nan')
    cores=re.search(r'cores=([\d.]+)',pt[0]).group(1) if pt else '-'
    fin=[l for l in L if l.split()[1:2]==['{"status":'] or ' {"status"' in l]
    T=json.loads(fin[-1].split(None,1)[1])['time'] if fin else None
    st=json.loads(fin[-1].split(None,1)[1])['status'] if fin else '-'
    v={}
    for k,p in pats:
        xs=[float(m.group(1)) for l in L for m in [re.search(p,l)] if m]
        v[k]=(xs[0] if xs else 0) if k=='sym' else sum(xs)
    print(f"{f[:-4]:30s} 読込 {first:5.2f} 根まで {pre:6.2f} cores {cores:>4s} 全体 {T if T is None else round(T,2)} {st} | "+' '.join(f"{k} {x:.2f}" for k,x in v.items() if x))
