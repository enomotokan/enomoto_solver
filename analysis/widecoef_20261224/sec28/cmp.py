import glob,collections,sys,os
sys.path.insert(0,"/home/user/enomoto_solver/scripts"); import lp_fuzz_wide as w
for f in "dne":
    if f=="e": os.environ["WIDE_EQ"]="all"
    D={}
    for v in "01":
        D[v]={}
        for g in glob.glob(f"{f}_{v}_*.txt"):
            for l in open(g,errors="replace"):
                q=l.split()
                if q and q[0]=="C" and len(q)==7: D[v][int(q[1])]=(q[2],q[3],float(q[4]))
        d=D[v]; print(f,"FREE",v,len(d),dict(collections.Counter(x[0] for x in d.values())),"破れ>1e-6",sum(x[0]=="optimal" and x[2]>1e-6 for x in d.values()))
    df=[s for s in sorted(D["0"]) if s in D["1"] and D["0"][s][:2]!=D["1"][s][:2]]
    big=[s for s in df if D["0"][s][0]!=D["1"][s][0] or abs(float(D["0"][s][1])-float(D["1"][s][1]))>1e-6*(1+abs(float(D["0"][s][1])))]
    print("  文字まで違う",len(df),"状態か値が違う",len(big))
    for s in big:
        p=w.gen(s,True); print("  ",s,D["0"][s],D["1"][s],"HiGHS",w.highs(p,False),w.highs(p,True))
