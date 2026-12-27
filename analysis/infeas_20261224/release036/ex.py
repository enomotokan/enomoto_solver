from enomoto_solver import Model
m=Model(); x=m.add_variable(int,0,1); y=m.add_variable(int,0,1)
m.add_constraint(0.1*3*x<=0.3*y); m.set_objective(-5*x+y,"minimize"); r=m.solve(log=False); print("例1 (正しい値 -4):",r.status if hasattr(r,"status") else r, getattr(r,"objective_value",getattr(r,"objective",None)), x.value if hasattr(x,"value") else None)
for T in(float,int):
    m=Model(); x=m.add_variable(T,0,10); m.add_constraint(0.1*x+0.2*x-0.3*x<=0); m.set_objective(x,"maximize"); r=m.solve(log=False); print("例2",T.__name__,"(正しい値 10):",r.status if hasattr(r,"status") else r, getattr(r,"objective_value",getattr(r,"objective",None)), x.value if hasattr(x,"value") else None)
