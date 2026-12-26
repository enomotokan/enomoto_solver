"""neos-631710 の前処理後の問題 (DUMP_PRESOLVED2) で、x <= y の行を詰め込み行のクリークで Σ x <= y にまとめ、行の数と LP を前後で比べる: n6lp.py 問題.mps"""
import highspy,time,sys
f=sys.argv[1]
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(f); l=h.getLp(); A=l.a_matrix_
lo,up,cl,cu,c=map(list,(l.row_lower_,l.row_upper_,l.col_lower_,l.col_upper_,l.col_cost_)); s,i,v=map(list,(A.start_,A.index_,A.value_))
rows=[[] for _ in lo]
for j in range(l.num_col_):
    for k in range(s[j],s[j+1]): rows[i[k]].append((j,v[k]))
def solve(rows,lo,up):
    g=highspy.Highs(); g.setOptionValue("output_flag",False); g.setOptionValue("threads",1); g.setOptionValue("solver","simplex")
    for j in range(len(c)): g.addCol(c[j],cl[j],cu[j],0,[],[])
    for r,a,b in zip(rows,lo,up): g.addRow(a,b,len(r),[j for j,_ in r],[x for _,x in r])
    t=time.time(); g.run(); inf=g.getInfo(); print(len(rows),inf.objective_function_value+l.offset_,inf.simplex_iteration_count,round(time.time()-t,2),flush=True)
solve(rows,lo,up)
two={}; packs=[]
for q,r in enumerate(rows):
    if len(r)==2 and up[q]==0 and lo[q]<-1e29 and r[0][1]*r[1][1]<0:
        x,y=(r[0][0],r[1][0]) if r[0][1]>0 else (r[1][0],r[0][0])
        two.setdefault(y,{})[x]=q
    pos=[j for j,x in r if x==1]
    if len(pos)>2 and lo[q]<-1e29 and up[q]+0==1-(len(r)-len(pos)) and all(abs(x)==1 for _,x in r): packs.append((q,set(pos)))
drop=set(); new=[]; bypos={}
for q,p in packs:
    for j in p: bypos.setdefault(j,[]).append((q,p))
for y,d in two.items():
    left=set(d)
    while left:
        best=set()
        for x in left:
            for q,p in bypos.get(x,[]):
                if len(p&left)>len(best): best=p&left
        if len(best)<2: break
        new.append([(x,1.) for x in sorted(best)]+[(y,-1.)]); drop|={d[x] for x in best}; left-=best
print("消える",len(drop),"新",len(new))
k=[q for q in range(len(rows)) if q not in drop]
solve([rows[q] for q in k]+new,[lo[q] for q in k]+[-1e30]*len(new),[up[q] for q in k]+[0.]*len(new))
