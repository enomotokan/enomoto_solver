"""走らせる形を書き出す: python forms.py <MPS> <出す場所>。h = HiGHS の前処理だけ、d = 1 本化 + しきい値の行 (写し・入れ替えつき)、x = 写し・入れ替えのクリークを行で足すだけ。
形が正しいことの目安に、HiGHS で h を 40 秒解いて得た解が d・x を満たすかも見る"""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from onemerge import *
p=os.path.basename(sys.argv[1]).split('.mps')[0]; W=sys.argv[2]; m=read(sys.argv[1]); g=hpre(m,time_limit=30.); new=[]; C=cliques(g,tl=10,new=new); sw=swap(g,C); q,s=merge(g,C,True); G=merge.G; d,t=thresh(q,C,G); x,_=xfer(g,new+sw)
for a,b in (('h',g),('d',d),('x',x)): b=dict(b); b['rn']=[f'R{i}' for i in range(b['A'].shape[0])]; write(b,f'{W}/{p}_{a}.mps')
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("threads",1); h.setOptionValue("time_limit",40.); h.passModel(toh(g)); h.run(); z=np.array(h.getSolution().col_value); I=g['I']; z[I]=np.round(z[I])
v=lambda q: (lambda a: float(max(0,(q['rl']-a).max(),(a-q['ru']).max())))(q['A']@z)
print(p,stat(g),s,t,'d',d['A'].shape,'x',x['A'].shape,'解',h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value,'破れ h/d/x',v(g),v(d),v(x),flush=True)
