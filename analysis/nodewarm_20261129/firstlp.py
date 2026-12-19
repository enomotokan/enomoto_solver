import sys,re,gzip
pat=re.compile(r"MIP:\s+([\d.]+)s nodes\s+(\d+).*?\(first (\d+), lps (\d+)\).*?lp_rows (\d+)")
for fn in sys.argv[1:]:
    op=gzip.open if fn.endswith('.gz') else open
    prev=None; bad=[]
    with op(fn,'rt',errors='replace') as f:
        for line in f:
            m=pat.search(line)
            if not m: continue
            t,nd,fi,lps,rows=float(m[1]),int(m[2]),int(m[3]),int(m[4]),int(m[5])
            if prev and lps>prev[3]:
                per=(fi-prev[2])/(lps-prev[3])
                if per>3000: bad.append((prev[0],t,nd,lps-prev[3],int(per),rows))
            if prev and lps<prev[3]: prev=None
            prev=(t,nd,fi,lps)
    secs=sum(b[1]-b[0] for b in bad)
    print(fn.split('/')[-1], "高反復区間 %d 本, 計 %.0f 秒"%(len(bad),secs), bad[:3] if bad else "")
