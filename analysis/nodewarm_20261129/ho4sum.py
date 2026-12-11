import sys,re,statistics as S
for fn in sys.argv[1:]:
    L=open(fn,errors='replace').read().splitlines()
    res=[l for l in L if l.startswith('{"status"')]
    r=res[-1][:90] if res else '?'
    ho=[l for l in L if l.startswith('HO4DIAG') and ' resolve 0 ' in l]
    its=[];tl=0;first=None;heavy=0;hsec=0
    for l in ho:
        m=re.search(r'first (\w+) (\d+) iters ([\d.]+)s retry (\S+)',l)
        st,it,sec=m[1],int(m[2]),float(m[3])
        if first is None: first=(st,it,m[4][:20])
        its.append((it,sec))
        if st!='Optimal' and st!='Infeasible' and st!='ObjectiveBound': tl+=1
    if its:
        med=S.median([i for i,_ in its]) or 1
        tot=sum(s for _,s in its)
        hv=[(i,s) for i,s in its if i>max(20*med,1000)]
        print(f"{fn[:-4]:22s} LP {len(its):6d} med {med:6.0f} tot {tot:6.1f}s  >20xmed {len(hv):4d} ({sum(s for _,s in hv):5.1f}s) notopt {tl:3d} first {first}  {r[11:60]}")
    else: print(fn,"no tree", r[11:60])
    q={}
    for l in L:
        if l.startswith('QPOP'):
            f=l.split(); k=f[4]+'w'+f[6]; q.setdefault(k,[]).append(int(f[16]))
    print("    ", {k:(len(v),int(sum(v)/len(v))) for k,v in sorted(q.items())})
