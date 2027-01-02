exec(open('ro2.py').read())
NEED=lambda a,b:b
print('向き',collections.Counter(TH[a] and tuple(TH[a]) for a in TH).most_common(3),'需要の端の組',len({e for e,_,_ in D}),'端が同じ',sum(len(set(e))<2 for e,_,_ in D))
for s in range(10):
    z,b=cut((s,)); o=sum(w for e,w,_ in D if e[0]==s and e[1]!=s); i=sum(w for e,w,_ in D if e[1]==s and e[0]!=s); print('地点',s,'辺',len(z),'出',o,'入',i,'値',round(b),'LP',round(x[z].sum()),'最適',round(xs[z].sum()))
e=next(iter(edge)); print('段の容量・費用の例');
for e in list(edge)[:4]: print([float(mod[edge[e][0]][q]) for q in sorted(e)],[float(cs[e][1][q]) for q in sorted(e)],'LP',[round(x[q],2) for q in sorted(e)],'最適',[int(xs[q]) for q in sorted(e)],'固定1',[q in fixed1 for q in sorted(e)])
