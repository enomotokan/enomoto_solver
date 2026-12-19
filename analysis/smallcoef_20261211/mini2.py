"""min -c x5 (- c x4) s.t. a x5 (+ 5 x4) <= b, 0 <= x5 <= U: python mini2.py c a b U with_x4"""
import sys
from enomoto_solver import Model
c, a, b, U = map(float, sys.argv[1:5]); w4 = sys.argv[5] == "1"
M = Model()
x5 = M.add_variable(float, 0, U)
if w4:
    x4 = M.add_variable(float, 0, 1000); M.set_objective(-c * x4 - c * x5); M.add_constraint(5.0 * x4 + a * x5 <= b)
else:
    M.set_objective(-c * x5); M.add_constraint(a * x5 <= b)
so = M.solve()
print(sys.argv[1:], so.status, repr(so.objective), x5.value)
