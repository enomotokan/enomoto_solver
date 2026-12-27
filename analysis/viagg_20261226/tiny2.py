from enomoto_solver import Model
I=float("inf")
def us(v,obj,rows):
    M=Model(); X=[M.add_variable(t,l,u) for t,l,u in v]; M.set_objective(sum((c*x for c,x in zip(obj,X)),0*X[0]))
    for r,l,u in rows:
        e=sum(a*X[j] for j,a in r)
        if l==u: M.add_constraint(e==l)
        elif l>-I: M.add_constraint(e>=l)
        else: M.add_constraint(e<=u)
    return M.solve(threads=1).objective
t=5e-17
for T in (int,float):
  B=(T,0,1)
  for name,want,v,o,r in [
   ("強制行 tx+y<=0",-1,[B,B],[-1,-1],[([(0,t),(1,1)],-I,0)]),
   ("強制行の後 tx+y==0",-1,[B,B],[-1,-1],[([(0,t),(1,1)],0,0)]),
   ("全部屑 tx+tz<=0",-2,[B,B],[-1,-1],[([(0,t),(1,t)],-I,0)]),
   ("固定の後 tx+y<=1, y>=1",-2,[B,B],[-1,-1],[([(0,t),(1,1)],-I,1),([(1,1)],1,I)]),
   ("ふつうの行の中 tx+y+z<=1",-2,[B,B,B],[-1,-1,-1],[([(0,t),(1,1),(2,1)],-I,1)]),
   ("カバー tx+3y+3z<=3",-2,[B,B,B],[-1,-1,-1],[([(0,t),(1,3),(2,3)],-I,3)]),
   ("等式 tx+y+z==1",-2,[B,B,B],[-1,-1,-1],[([(0,t),(1,1),(2,1)],1,1)])]:
      print("R",T.__name__,name,us(v,o,r),"屑を0とみた値",want)
