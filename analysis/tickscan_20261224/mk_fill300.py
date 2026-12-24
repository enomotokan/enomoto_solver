import json
D='analysis/tickscan_20261224/'
ps=list(dict.fromkeys(j[0] for j in json.load(open(D+'jobs_ab_t1.json'))))
def mk(th,seeds,f):
    o=[]
    for s in seeds:
        for i,p in enumerate(ps):
            a=[[p,"ours",s,300,f"def_t{th}x300",{"THREADS":th}],[p,"ours",s,300,f"csdhp_t{th}x300",{"ENOMOTO_MIP_TICKFILL":"csdhp","THREADS":th}]]
            o+=a if (i+s)%2 else a[::-1]
    json.dump(o,open(D+f,'w')); print(f,len(o),len(ps))
mk(4,[1,2],'jobs_fill300_t4.json'); mk(1,[3,4],'jobs_fill300_t1.json')
