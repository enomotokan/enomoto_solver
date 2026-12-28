# HiGHS 1.16.1 の種 1〜10 と並べ替え q1・q2 (1T、60 秒)。リポジトリの根から
import highspy,time
for p in ('neos859080','stein45inf'):
    for n,ss in ((p,range(1,11)),(p+'_q1',(1,)),(p+'_q2',(1,))):
        o=[]
        for s in ss:
            h=highspy.Highs()
            for k,v in dict(output_flag=False,threads=1,time_limit=60.,random_seed=s).items(): h.setOptionValue(k,v)
            h.readModel(f'.miplib_cache/{n}.mps'); t=time.time(); h.run()
            o.append((h.modelStatusToString(h.getModelStatus())[:5],h.getInfo().mip_node_count,round(time.time()-t,2)))
        print(n,*o,flush=True)
