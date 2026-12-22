import re,sys
for p in sys.argv[1:]:
    calls=[]; cur=None
    for l in open(f'tr_{p}.err'):
        m=re.search(r'enumdbg rows (\d+) of (\d+) pw (\S+) cap (\S+) lg (\S+) gain (\d+)',l)
        if not m: continue
        r,n,pw,cap,lg,g=int(m[1]),int(m[2]),float(m[3]),float(m[4]),float(m[5]),int(m[6])
        if r==0 or cur is None or n!=cur['n']:
            cur={'n':n,'pts':[]}; calls.append(cur)
        cur['pts'].append((r,pw,cap,g))
    for c in calls:
        pts=c['pts']; r,pw,cap,g=pts[-1]; pw0=pts[0][1]
        if pw-pw0 < 0.5*cap: continue
        # 窓: 幅 cap ごとの得 / 手間 (1e9 あたり)
        out=[]; ws=pw0; gs=0; k=0
        for (r_,pw_,cap_,g_) in pts:
            if pw_-ws>=cap_:
                out.append(f'{(g_-gs)/((pw_-ws)/1e9):.0f}'); ws=pw_; gs=g_
        print(f'{p}: rows {r}/{c["n"]} pw {pw0:.2e}->{pw:.2e} cap {cap:.2e} gain {g}; 窓ごとの得/1e9: {" ".join(out[:12])}{" ..." if len(out)>12 else ""} (窓 {len(out)})')
