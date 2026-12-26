import sys,glob,re
src=open("/home/user/enomoto_solver/analysis/rootjump_20261226/poolviol.py").read().split("L, P = load")[0]; exec(src)
fs=sorted(glob.glob(sys.argv[1]+"/*.mps"),key=lambda f:int(re.search(r"_r(\d+)",f)[1]))[-3:]; P=load(sys.argv[2]); m0=4240; pp,cP,vP,uP,mP=rows(P)
def key(p,c,v,u,i):
    a=v[p[i]:p[i+1]]; s=abs(a).max(); return (c[p[i]:p[i+1]].tobytes(),tuple(np.round(a/s,5)+0.0))
K=[key(pp,cP,vP,uP,i) for i in range(m0,mP)]; prev=None; V=[];I=[]
for f in fs:
    L=load(f); pl,cL,vL,uL,mL=rows(L); S={key(pl,cL,vL,uL,i) for i in range(m0,mL)}; inn=np.array([k in S for k in K]); L.run(); x=np.array(L.getSolution().col_value)
    act=np.add.reduceat(np.append(vP*x[cP],0.0),pp[m0:mP]); bad=act-uP[m0:mP]>1e-6*(1+abs(uP[m0:mP])); V.append(bad); I.append(inn)
    print(f.split("/")[-1],"目的",round(L.getInfo().objective_function_value,2),"LP のカット",mL-m0,"うちプールにもある",int(inn.sum()),"破られたプール",int(bad.sum()),"うち LP にある",int((bad&inn).sum()),flush=True)
b=V[2]; print("最後に破られた",int(b.sum()),": 前の周でも破られていた",int((b&V[1]).sum()),"| 前の周の LP にあった",int((b&I[1]).sum()),"| 2 つ前の LP にあった",int((b&I[0]).sum()))
b1=V[1]; print("前の周で破られた",int(b1.sum()),"うち次の周の LP に入った",int((b1&I[2]).sum()))
