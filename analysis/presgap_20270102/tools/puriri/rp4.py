import sys; sys.argv=['x',sys.argv[1]]
exec(open(sys.argv[1]+'/rp3.py').read().split("for it in range(3)")[0])
for t in (14,13,12,11):
    u=P.u.copy(); u[sel[t]]=0; g=zero(P,sel[t]); l2,u2=g; d=dict(o,lb=l2,ub=u2); z=lp(d,tl=20); print(f'y{t+1}=0 LP',z[:2],'新しく 1 に',int(((l2>.5)&(P.l<.5)&o['I']).sum()),'0 に',int(((u2<.5)&(P.u>.5)&o['I']).sum()))
    H=highspy.Highs(); H.setOptionValue("output_flag",False); H.setOptionValue("threads",1); H.setOptionValue("time_limit",20.); H.passModel(toh(dict(d,c=np.zeros(len(d['c'])),cn=None,rn=None))); H.run(); print('   実行可能性',H.modelStatusToString(H.getModelStatus()),H.getInfo().mip_node_count,flush=True)
