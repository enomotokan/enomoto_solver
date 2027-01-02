# 写し・入れ替え・1 本化・しきい値の形が、HiGHS で得た解をすべて満たすかを見る
import sys; from onemerge import *
m=read(sys.argv[1]); g=hpre(m,time_limit=30.); new=[]; C=cliques(g,new=new); sw=swap(g,C); qs=dict(D=merge(g,C,True)[0]); G=merge.G; qs.update(B=merge(g,C,False)[0],T=nodes(g,C)[0],H=thresh(g,C,G)[0],X=xfer(g,new+sw)[0])
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("threads",1); h.setOptionValue("time_limit",40.); h.passModel(toh(g)); h.run(); x=np.array(h.getSolution().col_value); I=g['I']; x[I]=np.round(x[I])
v=lambda q: (lambda a: float(max(0,(q['rl']-a).max(),(a-q['ru']).max())))(q['A']@x)
print(sys.argv[1].split('/')[-1],h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value,'元',v(g),{k:v(q) for k,q in qs.items()},'写し',len(new),'入れ替え',len(sw),'LP X',lp(qs['X'],tl=20)[:2])
