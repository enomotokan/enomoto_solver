import sys,collections
d=collections.defaultdict(dict)
for l in open(sys.argv[1]):
    q=l.split()
    if len(q)<6: continue
    d[q[0],q[1],q[2]][q[3]]=float(q[5])
D=[(x['libJ']-x['libR'],k,x) for k,x in d.items() if len(x)==2]; D.sort(key=lambda t:t[0])
print(len(D),'種 計',round(sum(x['libR'] for _,_,x in D)),round(sum(x['libJ'] for _,_,x in D)))
for t in D[-4:][::-1]+D[:3]: print(t)
