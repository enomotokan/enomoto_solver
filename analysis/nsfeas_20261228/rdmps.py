import gzip,sys,collections
def read(path):
    rows={};obj=None;cols=collections.OrderedDict();rhs={};rng={};bnd={};integ=set();sec=None;intm=False
    for line in gzip.open(path,'rt'):
        if line.startswith('*') or not line.strip(): continue
        if not line[0].isspace():
            sec=line.split()[0]; continue
        t=line.split()
        if sec=='ROWS':
            if t[0]=='N' and obj is None: obj=t[1]
            rows[t[1]]=t[0]
        elif sec=='COLUMNS':
            if 'MARKER' in line:
                intm = 'INTORG' in line; continue
            c=t[0]; d=cols.setdefault(c,{})
            if intm: integ.add(c)
            for i in range(1,len(t),2): d[t[i]]=float(t[i+1])
        elif sec=='RHS':
            for i in range(1,len(t),2): rhs[t[i]]=float(t[i+1])
        elif sec=='RANGES':
            for i in range(1,len(t),2): rng[t[i]]=float(t[i+1])
        elif sec=='BOUNDS':
            typ,c=t[0],t[2]; v=float(t[3]) if len(t)>3 else None
            lo,up=bnd.get(c,(0.0,None))
            if typ=='UP': up=v
            elif typ=='LO': lo=v
            elif typ=='FX': lo=up=v
            elif typ=='FR': lo,up=None,None
            elif typ=='MI': lo=None
            elif typ=='BV': lo,up=0,1; integ.add(c)
            elif typ=='LI': lo=v; integ.add(c)
            elif typ=='UI': up=v; integ.add(c)
            bnd[c]=(lo,up)
    return rows,obj,cols,rhs,rng,bnd,integ
